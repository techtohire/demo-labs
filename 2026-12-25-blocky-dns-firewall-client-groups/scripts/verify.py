#!/usr/bin/env python3
"""scripts/verify.py — End-to-End 6/6 Verification for 0xERR0R/blocky v0.39.0 DNS Firewall Lab."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-blocky-dns-firewall-client-groups")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def dig_short(cid: str, server: str, domain: str, timeout: int = 2) -> tuple[int, str]:
    rc, out = dexec(cid, f"dig +short +time={timeout} +tries=1 @{server} {domain} A")
    return rc, out.strip()


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("node_type") == "docker"}

    corp = nodes["Corp-Client"]
    fw = nodes["Edge-FRR-FW"]
    blocky = nodes["Blocky-DNS-FW"]
    upstream = nodes["Upstream-DNS"]
    guest = nodes["Guest-Untrusted"]

    results = []
    lines = ["=== Blocky v0.39.0 DNS Firewall & Client-Group Policy Verification ==="]

    def record(name: str, ok: bool, detail: str):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        msg = f"[{tag}] {name}: {detail}"
        lines.append(msg)
        print(msg)

    # Start live wire capture on Edge-FRR-FW
    dexec(fw, "rm -f /tmp/dns-fw-capture.pcap && nohup tcpdump -i any -s 0 -w /tmp/dns-fw-capture.pcap 'port 53 or port 4000' >/dev/null 2>&1 </dev/null &")
    time.sleep(0.8)

    # T1: Edge-FRR-FW drops direct DNS bypass to Upstream-DNS (10.83.20.10) & Guest API (:4000)
    rc_corp_byp, out_corp_byp = dig_short(corp, "10.83.20.10", "packages.corp.lab", timeout=2)
    rc_guest_byp, out_guest_byp = dig_short(guest, "10.83.20.10", "packages.corp.lab", timeout=2)
    rc_guest_api, _ = dexec(guest, "curl -sS --max-time 2 http://172.16.83.10:4000/metrics")
    _, fw_drops = dexec(fw, "(iptables-nft -nvL FORWARD 2>/dev/null || iptables -nvL FORWARD) | grep DROP")
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP", fw_drops, re.M))
    t1_ok = (rc_corp_byp != 0) and (rc_guest_byp != 0) and (rc_guest_api != 0) and (drop_pkts >= 3)
    record(
        "T1_FW_BLOCKS_DIRECT_DNS_BYPASS_AND_GUEST_API",
        t1_ok,
        f"corp_direct_rc={rc_corp_byp}, guest_direct_rc={rc_guest_byp}, guest_api_rc={rc_guest_api}, fw_drop_pkts={drop_pkts}",
    )

    # T2: Corp-Client clean external forwarding + Blocky customDNS split-horizon
    rc_pkg, ip_pkg = dig_short(corp, "172.16.83.10", "packages.corp.lab")
    rc_upd, ip_upd = dig_short(corp, "172.16.83.10", "updates.trusted.lab")
    rc_siem, ip_siem = dig_short(corp, "172.16.83.10", "siem.corp.lab")
    t2_ok = (ip_pkg == "198.51.100.10") and (ip_upd == "198.51.100.20") and (ip_siem == "172.16.83.50")
    record(
        "T2_CORP_ALLOWS_CLEAN_AND_CUSTOM_DNS",
        t2_ok,
        f"packages.corp.lab={ip_pkg}, updates.trusted.lab={ip_upd}, siem.corp.lab={ip_siem}",
    )

    # T3: Malware & C2 domains sinkholed to 0.0.0.0 by Blocky (never reaching Upstream-DNS!)
    rc_c2, ip_c2 = dig_short(corp, "172.16.83.10", "c2.evil.lab")
    rc_bea, ip_bea = dig_short(corp, "172.16.83.10", "beacon.malware.lab")
    _, up_log_after_c2 = dexec(upstream, "cat /var/log/upstream-dns.log 2>/dev/null || true")
    c2_leaked_upstream = ("c2.evil.lab" in up_log_after_c2) or ("beacon.malware.lab" in up_log_after_c2)
    t3_ok = (ip_c2 == "0.0.0.0") and (ip_bea == "0.0.0.0") and (not c2_leaked_upstream)
    record(
        "T3_MALWARE_C2_SINKHOLED_ZERO_IP",
        t3_ok,
        f"c2.evil.lab={ip_c2}, beacon.malware.lab={ip_bea}, leaked_to_upstream={c2_leaked_upstream}",
    )

    # T4: Per-subnet clientGroupsBlock differentiation (Corp allowed shadow-ai, Guest sinkholed!)
    _, corp_ai = dig_short(corp, "172.16.83.10", "shadow-ai.external.lab")
    _, guest_ai = dig_short(guest, "172.16.83.10", "shadow-ai.external.lab")
    _, guest_paste = dig_short(guest, "172.16.83.10", "paste.unapproved.lab")
    _, guest_pkg = dig_short(guest, "172.16.83.10", "packages.corp.lab")
    t4_ok = (corp_ai == "198.51.100.77") and (guest_ai == "0.0.0.0") and (guest_paste == "0.0.0.0") and (guest_pkg == "198.51.100.10")
    record(
        "T4_PER_SUBNET_CLIENT_GROUP_DIFFERENTIATION",
        t4_ok,
        f"corp_shadow_ai={corp_ai}, guest_shadow_ai={guest_ai}, guest_paste={guest_paste}, guest_packages={guest_pkg}",
    )

    # T5: Blocky REST blocking API + Prometheus metrics telemetry (from Corp-Client :4000)
    _, status_raw = dexec(corp, "curl -sS http://172.16.83.10:4000/api/blocking/status")
    _, metrics_raw = dexec(corp, "curl -sS http://172.16.83.10:4000/metrics")
    blocked_matches = re.findall(r'blocky_response_total\{[^}]*response_type="BLOCKED"[^}]*\}\s+([0-9.]+)', metrics_raw)
    blocked_total = int(sum(float(x) for x in blocked_matches))
    resolved_matches = re.findall(r'blocky_response_total\{[^}]*response_type="RESOLVED"[^}]*\}\s+([0-9.]+)', metrics_raw)
    resolved_total = int(sum(float(x) for x in resolved_matches))
    custom_matches = re.findall(r'blocky_response_total\{[^}]*response_type="CUSTOMDNS"[^}]*\}\s+([0-9.]+)', metrics_raw)
    custom_total = int(sum(float(x) for x in custom_matches))
    status_enabled = False
    try:
        status_enabled = json.loads(status_raw).get("enabled") is True
    except Exception:
        pass
    t5_ok = status_enabled and (blocked_total >= 4) and (resolved_total >= 4) and (custom_total >= 1)
    record(
        "T5_PROMETHEUS_METRICS_AND_BLOCKING_API",
        t5_ok,
        f"blocking_enabled={status_enabled}, blocked_total={blocked_total}, resolved_total={resolved_total}, customdns_total={custom_total}",
    )

    # Save telemetry & logs
    (CAP_DIR / "blocky-metrics.prom").write_text("\n".join(l for l in metrics_raw.splitlines() if l.startswith("blocky_")) + "\n")
    _, blocky_log = dexec(blocky, "cat /var/log/blocky.log")
    (CAP_DIR / "blocky-events.jsonl").write_text(blocky_log + "\n")
    _, up_log = dexec(upstream, "cat /var/log/upstream-dns.log 2>/dev/null || true")
    (CAP_DIR / "upstream-dns.log").write_text(up_log + "\n")

    # T6: Stop tcpdump and verify live PCAP captures forced DNS interception
    time.sleep(0.6)
    dexec(fw, "killall tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_path = CAP_DIR / "dns-fw-capture.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/dns-fw-capture.pcap", str(pcap_path)], check=True)
    _, pcap_dns = dexec(fw, "tcpdump -nn -r /tmp/dns-fw-capture.pcap 'port 53' 2>/dev/null | wc -l")
    _, pcap_api = dexec(fw, "tcpdump -nn -r /tmp/dns-fw-capture.pcap 'tcp port 4000' 2>/dev/null | wc -l")
    dns_pkts = int(pcap_dns.strip() or "0")
    api_pkts = int(pcap_api.strip() or "0")
    pcap_bytes = pcap_path.stat().st_size if pcap_path.exists() else 0
    t6_ok = (pcap_bytes > 500) and (dns_pkts >= 16) and (api_pkts >= 8)
    record(
        "T6_WIRE_PCAP_PROOF_FORCED_DNS_SINKHOLE",
        t6_ok,
        f"pcap_bytes={pcap_bytes}, dns_53_pkts={dns_pkts}, api_4000_pkts={api_pkts}",
    )

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    lines.append(summary)
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
