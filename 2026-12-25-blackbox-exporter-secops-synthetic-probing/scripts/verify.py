#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for Blackbox Exporter SecOps Synthetic Probing Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-blackbox-exporter-secops-synthetic-probing")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read())


def get_cids() -> dict:
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    return {
        n["name"]: n["properties"]["container_id"]
        for n in api("GET", f"/v2/projects/{pid}/nodes")
        if n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return (res.stdout + res.stderr).strip()


def probe(soc_cid: str, module: str, target: str) -> dict:
    raw = dexec(soc_cid, f"curl -sf --max-time 8 'http://127.0.0.1:9115/probe?module={module}&target={target}'")
    metrics = {}
    for ln in raw.splitlines():
        if ln.startswith("#") or not ln.strip():
            continue
        parts = ln.split()
        if len(parts) == 2:
            try:
                metrics[parts[0]] = float(parts[1])
            except ValueError:
                pass
    return {"raw": raw, "metrics": metrics}


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    soc, fw, dmz, db = cids["SOC-Blackbox"], cids["Edge-FRR-FW"], cids["DMZ-API"], cids["Core-DB"]

    ver = dexec(soc, "blackbox_exporter --version 2>&1 | head -n 1")
    print("=== Prometheus Blackbox Exporter SecOps Synthetic Probing — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth1 (DMZ interface)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/blackbox-probes.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/blackbox-probes.pcap 'port 8080 or port 8443 or icmp' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB down & Edge-FRR-FW blocks DMZ -> SOC-Blackbox :9115
    oob_soc = dexec(soc, "ip -br link show eth1")
    oob_dmz = dexec(dmz, "ip -br link show eth1")
    dmz_scrape = dexec(dmz, "curl -sf --max-time 2 http://10.40.10.10:9115/metrics >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_9115 = any("9115" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_soc and "DOWN" in oob_dmz and dmz_scrape == "BLOCKED" and drop_9115)
    summary["check1"] = {"oob_down": ("DOWN" in oob_soc and "DOWN" in oob_dmz), "dmz_to_soc_9115": dmz_scrape, "fw_drop_9115": drop_9115}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW blocks unauthorized DMZ -> SOC :9115 scrape")
    print(f"    OOB-soc={oob_soc} | dmz_to_9115={dmz_scrape} | fw_drop_9115={drop_9115}")
    if c1:
        passed += 1

    # CHECK 2: Phase 1 Healthy Baseline — ALL 3 synthetic modules pass (HTTP 200+regex, TCP banner, ICMP)
    p_http = probe(soc, "http_2xx_health", "http://172.16.40.10:8080/health")
    p_tcp = probe(soc, "tcp_banner_check", "172.16.40.10:8443")
    p_icmp_dmz = probe(soc, "icmp_reachability", "172.16.40.10")
    p_icmp_db = probe(soc, "icmp_reachability", "10.40.20.10")
    (CAP_DIR / "probe-baseline-http.prom").write_text(p_http["raw"] + "\n")
    (CAP_DIR / "probe-baseline-tcp.prom").write_text(p_tcp["raw"] + "\n")
    c2 = (
        p_http["metrics"].get("probe_success") == 1.0
        and p_http["metrics"].get("probe_http_status_code") == 200.0
        and p_tcp["metrics"].get("probe_success") == 1.0
        and p_icmp_dmz["metrics"].get("probe_success") == 1.0
        and p_icmp_db["metrics"].get("probe_success") == 1.0
    )
    summary["check2"] = {
        "http_success": p_http["metrics"].get("probe_success"),
        "http_status": p_http["metrics"].get("probe_http_status_code"),
        "tcp_banner_success": p_tcp["metrics"].get("probe_success"),
        "icmp_dmz_success": p_icmp_dmz["metrics"].get("probe_success"),
        "icmp_db_success": p_icmp_db["metrics"].get("probe_success"),
    }
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Phase 1 healthy baseline: HTTP 200+regex, TCP banner & ICMP all probe_success=1")
    print(f"    http={summary['check2']['http_success']} (code={summary['check2']['http_status']}) | tcp={summary['check2']['tcp_banner_success']} | icmp_dmz={summary['check2']['icmp_dmz_success']} | icmp_db={summary['check2']['icmp_db_success']}")
    if c2:
        passed += 1

    # CHECK 3: Phase 2A — HTTP 503 Outage Detection (HTTP fails while TCP :8443 & ICMP stay UP!)
    print("    -> Injecting DMZ-API HTTP 503 outage (echo degraded > /tmp/dmz_mode)...")
    dexec(dmz, "echo degraded > /tmp/dmz_mode")
    p_503 = probe(soc, "http_2xx_health", "http://172.16.40.10:8080/health")
    p_tcp_503 = probe(soc, "tcp_banner_check", "172.16.40.10:8443")
    c3 = (
        p_503["metrics"].get("probe_success") == 0.0
        and p_503["metrics"].get("probe_http_status_code") == 503.0
        and p_tcp_503["metrics"].get("probe_success") == 1.0
    )
    summary["check3"] = {"http_503_success": p_503["metrics"].get("probe_success"), "http_code": p_503["metrics"].get("probe_http_status_code"), "tcp_still_up": p_tcp_503["metrics"].get("probe_success")}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — L7 HTTP 503 outage isolated: probe_success=0 (code=503) while TCP :8443 stays UP!")
    print(f"    http_success={summary['check3']['http_503_success']} | code={summary['check3']['http_code']} | tcp_up={summary['check3']['tcp_still_up']}")
    if c3:
        passed += 1

    # CHECK 4: Phase 2B — Web Defacement / Body Integrity Tamper Caught (HTTP 200 but regex fails -> probe_success=0!)
    print("    -> Injecting DMZ-API silent HTTP 200 defacement (echo defaced > /tmp/dmz_mode)...")
    dexec(dmz, "echo defaced > /tmp/dmz_mode")
    p_def = probe(soc, "http_2xx_health", "http://172.16.40.10:8080/health")
    (CAP_DIR / "probe-defacement-alert.prom").write_text(p_def["raw"] + "\n")
    c4 = (
        p_def["metrics"].get("probe_success") == 0.0
        and p_def["metrics"].get("probe_http_status_code") == 200.0
        and p_def["metrics"].get("probe_failed_due_to_regex") == 1.0
    )
    summary["check4"] = {
        "defaced_success": p_def["metrics"].get("probe_success"),
        "defaced_http_code": p_def["metrics"].get("probe_http_status_code"),
        "failed_due_to_regex": p_def["metrics"].get("probe_failed_due_to_regex"),
    }
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Silent HTTP 200 web defacement caught via body regex (probe_failed_due_to_regex=1)!")
    print(f"    success={summary['check4']['defaced_success']} | http_code={summary['check4']['defaced_http_code']} | failed_due_to_regex={summary['check4']['failed_due_to_regex']}")
    if c4:
        passed += 1

    # CHECK 5: Phase 3 — Firewall L4 TCP :8443 Block + Full Recovery back to probe_success=1
    print("    -> Simulating L4 firewall drop on TCP :8443, then restoring full health...")
    dexec(dmz, "echo healthy > /tmp/dmz_mode")
    dexec(fw, "iptables-nft -I FORWARD 1 -i eth0 -o eth1 -d 172.16.40.10 -p tcp --dport 8443 -j DROP")
    p_tcp_drop = probe(soc, "tcp_banner_check", "172.16.40.10:8443")
    p_icmp_ok = probe(soc, "icmp_reachability", "172.16.40.10")
    dexec(fw, "iptables-nft -D FORWARD -i eth0 -o eth1 -d 172.16.40.10 -p tcp --dport 8443 -j DROP")
    p_http_rec = probe(soc, "http_2xx_health", "http://172.16.40.10:8080/health")
    p_tcp_rec = probe(soc, "tcp_banner_check", "172.16.40.10:8443")
    c5 = (
        p_tcp_drop["metrics"].get("probe_success") == 0.0
        and p_icmp_ok["metrics"].get("probe_success") == 1.0
        and p_http_rec["metrics"].get("probe_success") == 1.0
        and p_tcp_rec["metrics"].get("probe_success") == 1.0
    )
    summary["check5"] = {
        "tcp_blocked_success": p_tcp_drop["metrics"].get("probe_success"),
        "icmp_during_block": p_icmp_ok["metrics"].get("probe_success"),
        "recovered_http": p_http_rec["metrics"].get("probe_success"),
        "recovered_tcp": p_tcp_rec["metrics"].get("probe_success"),
    }
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — L4 firewall drop caught on TCP :8443 (ICMP still UP), then full recovery to 1.0!")
    print(f"    tcp_blocked={summary['check5']['tcp_blocked_success']} | icmp_up={summary['check5']['icmp_during_block']} | recovered_http={summary['check5']['recovered_http']} | recovered_tcp={summary['check5']['recovered_tcp']}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW DMZ interface
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "blackbox-probes.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/blackbox-probes.pcap", str(pcap_local)], check=True)
    pcap_size = pcap_local.stat().st_size
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/blackbox-probes.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    has_http = any(".8080" in ln for ln in pcap_dump.splitlines())
    has_tcp = any(".8443" in ln for ln in pcap_dump.splitlines())
    has_icmp = any("ICMP" in ln for ln in pcap_dump.splitlines())
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (pcap_size > 2000 and total_pkts >= 25 and has_http and has_tcp and has_icmp)
    summary["check6"] = {"pcap_bytes": pcap_size, "packets": total_pkts, "http": has_http, "tcp_8443": has_tcp, "icmp": has_icmp}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP forensics captured live HTTP :8080, TCP :8443 & ICMP synthetic probes!")
    print(f"    pcap_bytes={pcap_size} | packets={total_pkts} | http={has_http} | tcp8443={has_tcp} | icmp={has_icmp}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "blackbox-summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
