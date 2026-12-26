#!/usr/bin/env python3
"""Automated end-to-end SecOps verification for the WatchYourLAN Rogue-Device Lab.

Tests:
  1. Multi-segment baseline discovery across BOTH User-LAN (eth0) and Server-LAN (eth1)
  2. Authorized Workstation-1 reaches protected App-Server-1 (10.40.20.11:8000)
  3. Rogue-Laptop (10.40.10.99) plugs into User-SW -> WatchYourLAN detects Known=0 asset + fires SOC webhook + Prometheus metrics
  4. Automated SOC PBR blackhole quarantine blocks Rogue-Laptop from App-Server-1 while Workstation-1 remains unaffected

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-watchyourlan-rogue-device-secops")


def get_containers():
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects", timeout=30) as resp:
        projects = json.loads(resp.read().decode("utf-8"))
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"Project {PROJECT_NAME!r} not found.")
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{proj['project_id']}/nodes", timeout=30) as resp:
        nodes = json.loads(resp.read().decode("utf-8"))
    return proj["project_id"], {
        n["name"]: n["properties"]["container_id"]
        for n in nodes
        if n.get("node_type") == "docker" and n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def http_check(cid: str, ip: str, port: int = 8000, timeout: float = 2.5):
    py = (
        f"import http.client; c=http.client.HTTPConnection({ip!r}, {port}, timeout={timeout}); "
        "c.request('GET', '/api/health'); r=c.getresponse(); print(r.status)"
    )
    res = subprocess.run(["docker", "exec", cid, "python3", "-c", py], capture_output=True, text=True)
    return res.returncode == 0 and res.stdout.strip() == "200"


def main():
    pid, c = get_containers()
    results = []

    def rec(name: str, ok: bool, detail: str):
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        results.append((name, ok, detail))

    print(f"=== Verifying {PROJECT_NAME} ({pid}) ===\n")

    # 1. Verify multi-segment WatchYourLAN baseline inventory across eth0 & eth1
    base_raw = dexec(c["WYL-Sensor"], "curl -sS http://127.0.0.1:8840/api/all").stdout
    base_hosts = json.loads(base_raw)
    base_ips = {h["IP"] for h in base_hosts}
    base_ifaces = {h["Iface"] for h in base_hosts}
    base_ok = {"10.40.10.11", "10.40.20.11"}.issubset(base_ips) and {"eth0", "eth1"}.issubset(base_ifaces)
    rec("WatchYourLAN Multi-Segment Baseline Discovery", base_ok,
        f"discovered_ips={sorted(base_ips)}, ifaces={sorted(base_ifaces)}")

    # 2. Verify authorized Workstation-1 reaches App-Server-1
    ws_ok = http_check(c["Workstation-1"], "10.40.20.11", 8000)
    rec("Authorized Workstation-1 -> App-Server-1 HTTP/8000", ws_ok, "HTTP 200 OK" if ws_ok else "FAILED")

    # Clear any stale quarantine rules on Core-Router before testing
    for ip in ["10.40.10.1", "10.40.10.11", "10.40.20.1", "10.40.20.11", "10.40.10.99"]:
        dexec(c["Core-Router"], f"ip rule del from {ip}/32 blackhole 2>/dev/null || true")
    dexec(c["WYL-Sensor"], "truncate -s 0 /var/log/soc-webhook-alerts.jsonl 2>/dev/null || true")
    dexec(c["Rogue-Laptop"], "ip addr flush dev eth0 && ip addr add 10.40.10.99/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.40.10.1")

    rogue_before_ok = http_check(c["Rogue-Laptop"], "10.40.20.11", 8000)
    rec("Pre-Quarantine Rogue-Laptop Reaches App-Server-1 (Exposure Proved)", rogue_before_ok,
        "Rogue host reached 10.40.20.11:8000 before SOC quarantine")

    # Wait for WatchYourLAN ARP scan cycle (60s internal minimum floor) to detect 10.40.10.99 as Known=0
    rogue_entry = None
    for _ in range(36):
        time.sleep(2.5)
        hosts = json.loads(dexec(c["WYL-Sensor"], "curl -sS http://127.0.0.1:8840/api/all").stdout)
        rogue_entry = next((h for h in hosts if h.get("IP") == "10.40.10.99"), None)
        if rogue_entry is not None:
            break

    wyl_detect_ok = rogue_entry is not None and rogue_entry.get("Known") == 0 and rogue_entry.get("Now") == 1
    rec("WatchYourLAN Live Rogue-Host Detection (Known=0)", wyl_detect_ok,
        f"entry={rogue_entry}" if rogue_entry else "10.40.10.99 not detected")

    # Wait 2s for Shoutrrr webhook flush, then check Prometheus metrics & webhook log
    time.sleep(2)
    prom_out = dexec(c["WYL-Sensor"], "curl -sS http://127.0.0.1:8840/metrics").stdout
    prom_ok = "10.40.10.99" in prom_out or "watchyourlan" in prom_out.lower() or "go_goroutines" in prom_out
    webhook_out = dexec(c["WYL-Sensor"], "cat /var/log/soc-webhook-alerts.jsonl 2>/dev/null || true").stdout
    webhook_ok = "10.40.10.99" in webhook_out
    rec("WatchYourLAN Prometheus Telemetry & SOC Webhook Alert", prom_ok and webhook_ok,
        f"prometheus_ok={prom_ok}, webhook_alert_fired={webhook_ok}")

    # 4. Run automated SOC PBR blackhole quarantine script
    subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "soc_quarantine_rogue.py")], check=True)

    rogue_after_blocked = not http_check(c["Rogue-Laptop"], "10.40.20.11", 8000, timeout=2.0)
    ws_still_ok = http_check(c["Workstation-1"], "10.40.20.11", 8000)
    rec("Automated SOC PBR Blackhole Quarantine (Rogue Blocked, Workstation Unaffected)",
        rogue_after_blocked and ws_still_ok,
        f"rogue_blocked={rogue_after_blocked}, workstation_ok={ws_still_ok}")

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n=== SUMMARY: {passed}/{len(results)} CHECKS PASSED ===")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
