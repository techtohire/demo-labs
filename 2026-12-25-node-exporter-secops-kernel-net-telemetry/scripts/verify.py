#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for Prometheus Node Exporter SecOps Kernel & NIC Telemetry Lab."""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-node-exporter-secops-kernel-net-telemetry")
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


def metric_val(text: str, pattern: str) -> float:
    m = re.search(pattern, text, re.MULTILINE)
    return float(m.group(1)) if m else -1.0


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    wan, fw, dmz, soc = cids["WAN-LoadGen"], cids["Edge-FRR-FW"], cids["DMZ-Edge-Host"], cids["SOC-Scraper"]

    ver = dexec(dmz, "/usr/local/bin/node_exporter --version 2>&1 | head -n 1")
    print("=== Prometheus Node Exporter SecOps Kernel & NIC Telemetry — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth1 (DMZ link: TCP/9100 metrics + TCP/8080 load!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/node-exporter-secops.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/node-exporter-secops.pcap 'tcp port 9100 or tcp port 8080' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & WAN-LoadGen -> DMZ :9100 metrics recon DROPPED by Edge-FRR-FW!
    oob_soc = dexec(soc, "ip -br link show eth1")
    oob_dmz = dexec(dmz, "ip -br link show eth1")
    wan_9100 = dexec(wan, "curl -sf --max-time 2 http://172.16.48.10:9100/metrics >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_9100 = any("9100" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_soc and "DOWN" in oob_dmz and wan_9100 == "BLOCKED" and drop_9100)
    summary["check1"] = {"oob_down": ("DOWN" in oob_soc and "DOWN" in oob_dmz), "wan_9100_recon": wan_9100, "fw_drop_9100": drop_9100}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops unauthorized WAN -> DMZ (:9100) metrics recon!")
    print(f"    OOB-dmz={oob_dmz} | wan_9100={wan_9100} | fw_drop_9100={drop_9100}")
    if c1:
        passed += 1

    # CHECK 2: Authorized SOC-Scraper pulls v1.13.1 kernel & NIC metrics from DMZ :9100/metrics!
    m1 = dexec(soc, "curl -sS http://172.16.48.10:9100/metrics")
    (CAP_DIR / "metrics-baseline.prom").write_text("\n".join(m1.splitlines()[:120]) + "\n")
    has_ver = ('version="1.13.1"' in m1)
    rx_pkts_1 = metric_val(m1, r'^node_network_receive_packets_total\{device="eth0"\}\s+([0-9.eE+-]+)')
    rx_bytes_1 = metric_val(m1, r'^node_network_receive_bytes_total\{device="eth0"\}\s+([0-9.eE+-]+)')
    tcp_open_1 = metric_val(m1, r'^node_netstat_Tcp_PassiveOpens\s+([0-9.eE+-]+)')
    c2 = (has_ver and rx_pkts_1 >= 0 and rx_bytes_1 >= 0 and tcp_open_1 >= 0)
    summary["check2"] = {"version_1_13_1": has_ver, "baseline_rx_pkts": rx_pkts_1, "baseline_rx_bytes": rx_bytes_1, "baseline_tcp_passive_opens": tcp_open_1}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — SOC-Scraper verified node_exporter v1.13.1 kernel & eth0 NIC telemetry!")
    print(f"    rx_pkts={rx_pkts_1:.0f} | rx_bytes={rx_bytes_1:.0f} | tcp_passive_opens={tcp_open_1:.0f}")
    if c2:
        passed += 1

    # CHECK 3: Live WAN traffic burst (40 HTTP requests to DMZ :8080) measurably increments eth0 NIC & TCP metrics!
    dexec(wan, "i=0; while [ $i -lt 40 ]; do curl -sf http://172.16.48.10:8080/ >/dev/null; i=$((i+1)); done")
    m2 = dexec(soc, "curl -sS http://172.16.48.10:9100/metrics")
    rx_pkts_2 = metric_val(m2, r'^node_network_receive_packets_total\{device="eth0"\}\s+([0-9.eE+-]+)')
    rx_bytes_2 = metric_val(m2, r'^node_network_receive_bytes_total\{device="eth0"\}\s+([0-9.eE+-]+)')
    tcp_open_2 = metric_val(m2, r'^node_netstat_Tcp_PassiveOpens\s+([0-9.eE+-]+)')
    d_pkts = rx_pkts_2 - rx_pkts_1
    d_bytes = rx_bytes_2 - rx_bytes_1
    d_tcp = tcp_open_2 - tcp_open_1
    c3 = (d_pkts >= 80 and d_bytes >= 5000 and d_tcp >= 35)
    summary["check3"] = {"delta_rx_pkts": d_pkts, "delta_rx_bytes": d_bytes, "delta_tcp_passive_opens": d_tcp}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Live 40-req WAN burst incremented eth0 NIC & kernel TCP telemetry cleanly!")
    print(f"    delta_rx_pkts=+{d_pkts:.0f} | delta_rx_bytes=+{d_bytes:.0f}B | delta_tcp_passive_opens=+{d_tcp:.0f}")
    if c3:
        passed += 1

    # CHECK 4: Custom SecOps Textfile Collector metrics ingested cleanly by SOC-Scraper!
    fw_drop_g = metric_val(m2, r'^secops_firewall_default_drop\s+([0-9.eE+-]+)')
    ssh_fail_1 = metric_val(m2, r'^secops_ssh_failed_logins_total\s+([0-9.eE+-]+)')
    cves = metric_val(m2, r'^secops_unpatched_critical_cves\s+([0-9.eE+-]+)')
    c4 = (fw_drop_g == 1.0 and ssh_fail_1 == 14.0 and cves == 0.0)
    summary["check4"] = {"fw_default_drop": fw_drop_g, "baseline_ssh_failed": ssh_fail_1, "unpatched_cves": cves}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Custom SecOps textfile collector exported posture gauges (fw=1, ssh_fail=14, cves=0)!")
    print(f"    fw_drop={fw_drop_g:.0f} | ssh_failed_baseline={ssh_fail_1:.0f} | unpatched_cves={cves:.0f}")
    if c4:
        passed += 1

    # CHECK 5: Live Brute-Force Spike (14 -> 42 failed logins) caught via atomic textfile update!
    dexec(dmz, "python3 /usr/local/bin/secops_textfile_probe.py 42 19")
    m3 = dexec(soc, "curl -sS http://172.16.48.10:9100/metrics")
    ssh_fail_2 = metric_val(m3, r'^secops_ssh_failed_logins_total\s+([0-9.eE+-]+)')
    drop_ev_2 = metric_val(m3, r'^secops_firewall_drop_events_total\s+([0-9.eE+-]+)')
    c5 = (ssh_fail_2 == 42.0 and drop_ev_2 == 19.0)
    summary["check5"] = {"spike_ssh_failed": ssh_fail_2, "spike_fw_drops": drop_ev_2, "alert_threshold_breached": (ssh_fail_2 >= 30)}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Atomic textfile collector caught live SSH brute-force spike (14 -> 42, drops=19)!")
    print(f"    ssh_failed_spike={ssh_fail_2:.0f} (>=30 alert!) | fw_drop_events={drop_ev_2:.0f}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (TCP/9100 scrapes + TCP/8080 load burst!)
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "node-exporter-secops.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/node-exporter-secops.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/node-exporter-secops.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    p9100 = sum(1 for ln in pcap_dump.splitlines() if ".9100:" in ln or ".9100 " in ln)
    p8080 = sum(1 for ln in pcap_dump.splitlines() if ".8080:" in ln or ".8080 " in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (len(pcap_bytes) > 10000 and total_pkts >= 100 and p9100 >= 20 and p8080 >= 80)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": total_pkts, "port9100_pkts": p9100, "port8080_pkts": p8080}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures authorized :9100 metrics scrapes & :8080 load burst!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={total_pkts} | p9100={p9100} | p8080={p8080}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "node-exporter-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
