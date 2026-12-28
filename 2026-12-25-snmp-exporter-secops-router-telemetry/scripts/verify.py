#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Prometheus SNMP Exporter v0.31.0 SecOps Lab (Demo #76)."""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-snmp-exporter-secops-router-telemetry")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def extract_ifoper(metrics: str, iface: str) -> int | None:
    for line in metrics.splitlines():
        if line.startswith("ifOperStatus{") and f'ifDescr="{iface}"' in line:
            parts = line.split()
            if len(parts) >= 2:
                return int(float(parts[-1]))
    return None


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("SecOps-Scraper", "Mgmt-FRR-FW", "SNMP-Exporter-Hub", "Core-FRR-Router", "WAN-Spoofer")}

    results = []
    log_lines = ["=== Prometheus SNMP Exporter v0.31.0 Multi-Zone SecOps Router Telemetry Verification (Demo #76) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset FW counters & ensure dummy0 is UP
    dexec(cids["Mgmt-FRR-FW"], "/etc/mgmt-firewall.sh")
    dexec(cids["Core-FRR-Router"], "ip link set dummy0 up")

    # Start live packet-buffered tcpdump on Mgmt-FRR-FW (capturing :9116 TCP + :161 UDP)
    dexec(cids["Mgmt-FRR-FW"], "killall tcpdump 2>/dev/null || true")
    dexec(cids["Mgmt-FRR-FW"], "rm -f /tmp/snmp-telemetry.pcap && nohup tcpdump -U -i any -w /tmp/snmp-telemetry.pcap 'tcp port 9116 or udp port 161' >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Mgmt-FRR-FW blocks WAN-Spoofer (:9116 & UDP/161) AND blocks direct SecOps-Scraper UDP/161 bypass
    rc_w9116, _ = dexec(cids["WAN-Spoofer"], "nc -z -w 2 172.16.78.10 9116")
    rc_w161, _ = dexec(cids["WAN-Spoofer"], "snmpget -v2c -c secops-ro-78 -t 1 -r 0 10.78.20.10 1.3.6.1.2.1.1.5.0")
    rc_s161, _ = dexec(cids["SecOps-Scraper"], "snmpget -v2c -c secops-ro-78 -t 1 -r 0 10.78.20.10 1.3.6.1.2.1.1.5.0")
    _, fw_drops = dexec(cids["Mgmt-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep DROP")
    drop_total = sum(int(ln.split()[0]) for ln in fw_drops.splitlines() if ln.split() and ln.split()[0].isdigit())
    t1_ok = rc_w9116 != 0 and rc_w161 != 0 and rc_s161 != 0 and drop_total >= 3
    rec("T1_FW_BLOCKS_WAN_AND_DIRECT_SNMP_BYPASS", t1_ok, f"wan_9116_rc={rc_w9116}, wan_161_rc={rc_w161}, direct_161_rc={rc_s161}, fw_drop_pkts={drop_total}")

    # TEST 2: Authorized SecOps-Scraper polls snmp_exporter :9116 -> gets live Core-FRR-Router MIB telemetry
    scrape_url = "http://172.16.78.10:9116/snmp?target=10.78.20.10&module=if_mib_core&auth=secops_v2"
    rc_b, out_b = dexec(cids["SecOps-Scraper"], f"curl -sf '{scrape_url}'")
    (CAP_DIR / "snmp-baseline-metrics.prom").write_text(out_b + "\n")
    has_sysname = 'sysName{sysName="Core-FRR-Router-78"} 1' in out_b
    has_uptime = "sysUpTime " in out_b
    has_octets = "ifInOctets{" in out_b and "ifOutOctets{" in out_b
    eth0_up = extract_ifoper(out_b, "eth0")
    dummy0_up = extract_ifoper(out_b, "dummy0")
    t2_ok = rc_b == 0 and has_sysname and has_uptime and has_octets and eth0_up == 1 and dummy0_up == 1
    rec("T2_SNMP_EXPORTER_BASELINE_SCRAPE", t2_ok, f"sysName={has_sysname}, sysUpTime={has_uptime}, eth0_oper={eth0_up}, dummy0_oper={dummy0_up}")

    # TEST 3: Live interface flap detection — shut down dummy0 on Core-FRR-Router -> ifOperStatus drops 1 -> 2!
    # Net-SNMP refreshes its kernel IF-MIB table every ~15s by default; poll up to 22s to catch the real cache refresh.
    dexec(cids["Core-FRR-Router"], "ip link set dummy0 down")
    rc_d, out_d, dummy0_down = 1, "", None
    for _ in range(12):
        time.sleep(2.0)
        rc_d, out_d = dexec(cids["SecOps-Scraper"], f"curl -sf '{scrape_url}'")
        dummy0_down = extract_ifoper(out_d, "dummy0")
        if rc_d == 0 and dummy0_down == 2:
            break
    (CAP_DIR / "snmp-flap-metrics.prom").write_text(out_d + "\n")
    t3_ok = rc_d == 0 and dummy0_down == 2
    rec("T3_LIVE_INTERFACE_DOWN_DETECTED", t3_ok, f"dummy0_ifOperStatus_after_shutdown={dummy0_down} (expected 2=down)")

    # TEST 4: Restore dummy0 UP -> snmp_exporter immediately reports ifOperStatus == 1 (up) & scrape_duration_seconds
    dexec(cids["Core-FRR-Router"], "ip link set dummy0 up")
    rc_r, out_r, dummy0_restored = 1, "", None
    for _ in range(12):
        time.sleep(2.0)
        rc_r, out_r = dexec(cids["SecOps-Scraper"], f"curl -sf '{scrape_url}'")
        dummy0_restored = extract_ifoper(out_r, "dummy0")
        if rc_r == 0 and dummy0_restored == 1:
            break
    has_dur = "snmp_scrape_duration_seconds " in out_r
    t4_ok = rc_r == 0 and dummy0_restored == 1 and has_dur
    rec("T4_INTERFACE_RECOVERY_VERIFIED", t4_ok, f"dummy0_ifOperStatus_restored={dummy0_restored}, scrape_duration_metric={has_dur}")

    # TEST 5: Invalid auth profile rejected (HTTP 400) & exporter self-telemetry /metrics healthy
    _, bad_auth_code = dexec(cids["SecOps-Scraper"], "curl -s -o /dev/null -w '%{http_code}' 'http://172.16.78.10:9116/snmp?target=10.78.20.10&module=if_mib_core&auth=unknown_profile'")
    rc_self, out_self = dexec(cids["SecOps-Scraper"], "curl -sf http://172.16.78.10:9116/metrics")
    has_self = "snmp_request_errors_total" in out_self or "promhttp_metric_handler_requests_total" in out_self
    t5_ok = bad_auth_code.strip() == "400" and rc_self == 0 and has_self
    rec("T5_INVALID_AUTH_REJECTED_AND_SELF_METRICS", t5_ok, f"bad_auth_http={bad_auth_code.strip()}, self_metrics_ok={has_self}")

    # TEST 6: Wire PCAP proves BOTH routed HTTP :9116 scrapes AND routed UDP/161 SNMP walks with zero WAN leakage
    time.sleep(1.0)
    dexec(cids["Mgmt-FRR-FW"], "killall -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "snmp-exporter-telemetry.pcap"
    subprocess.run(["docker", "cp", f"{cids['Mgmt-FRR-FW']}:/tmp/snmp-telemetry.pcap", str(pcap_local)], check=True)
    _, p9116_s = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -r /tmp/snmp-telemetry.pcap tcp port 9116 2>/dev/null | wc -l")
    _, p161_s = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -r /tmp/snmp-telemetry.pcap udp port 161 2>/dev/null | wc -l")
    p9116 = int(p9116_s.strip()) if p9116_s.strip().isdigit() else 0
    p161 = int(p161_s.strip()) if p161_s.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    t6_ok = p9116 >= 20 and p161 >= 10 and pcap_bytes > 5000
    rec("T6_WIRE_PCAP_HTTP_9116_AND_SNMP_161", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_9116_pkts={p9116}, udp_161_pkts={p161}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
