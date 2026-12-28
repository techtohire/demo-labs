#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Syslog-NG SecOps JSON SIEM Collector Lab (Demo #80)."""
import json
import os
import shlex
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-syslog-ng-secops-json-siem-pipeline")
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


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Prod-Sensor", "Edge-FRR-FW", "Syslog-NG-Hub", "WAN-Spoofer")}

    results = []
    log_lines = ["=== Syslog-NG SecOps Structured JSON SIEM Collector Verification (Demo #80) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset FW counters & truncate collector logs cleanly
    dexec(cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Syslog-NG-Hub"], "rm -f /var/log/secops/critical-alerts.log /var/log/secops/auth-audit.log /var/log/secops/siem-events.jsonl && killall -HUP syslog-ng 2>/dev/null || true")
    time.sleep(0.5)

    # Start packet-buffered tcpdump on Edge-FRR-FW eth1 (TCP/514 wire)
    dexec(cids["Edge-FRR-FW"], "killall tcpdump 2>/dev/null || true")
    dexec(cids["Edge-FRR-FW"], "rm -f /tmp/syslog-ng.pcap && nohup tcpdump -U -i eth1 -w /tmp/syslog-ng.pcap tcp port 514 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Edge-FRR-FW drops WAN-Spoofer forged syslog injection on TCP/514
    rc_wan, _ = dexec(cids["WAN-Spoofer"], "printf '<130>Dec 25 12:00:00 wan-forged spoofa: FORGED_WAN_ALERT\\n' | nc -w 2 172.16.82.10 514")
    _, fw_line = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '172.16.82.10' | grep DROP | head -n1")
    drop_pkts = int(fw_line.split()[0]) if fw_line and fw_line.split()[0].isdigit() else 0
    t1_ok = rc_wan != 0 and drop_pkts >= 1
    rec("T1_EDGE_FW_BLOCKS_WAN_SYSLOG_SPOOF", t1_ok, f"wan_rc={rc_wan}, fw_drop_pkts={drop_pkts}")

    # TEST 2: Prod-Sensor streams 5 structured mixed-severity/facility syslog events over TCP/514
    send_py = """
import socket, time
events = [
    "<130>Dec 25 12:01:01 prod-edge-01 secops: PRIV_ESC sudo root escalation detected uid=1001",
    "<131>Dec 25 12:01:02 prod-edge-01 bgpd: BGP_HIJACK rogue prefix 198.51.100.0/24 announced by AS65999",
    "<86>Dec 25 12:01:03 prod-edge-01 sshd: SSH_FAIL invalid password for admin from 10.82.99.9",
    "<86>Dec 25 12:01:04 prod-edge-01 sshd: Accepted publickey for netops from 10.82.10.10",
    "<134>Dec 25 12:01:05 prod-edge-01 health: Routine telemetry heartbeat OK",
]
s = socket.create_connection(("172.16.82.10", 514), timeout=5)
for e in events:
    s.sendall((e + "\\n").encode())
    time.sleep(0.1)
s.close()
print("SENT_5_EVENTS")
"""
    rc_s, out_s = dexec(cids["Prod-Sensor"], f"python3 -c {shlex.quote(send_py)}")
    time.sleep(1.5)
    t2_ok = rc_s == 0 and "SENT_5_EVENTS" in out_s
    rec("T2_PROD_SENSOR_STREAMS_5_RFC_EVENTS", t2_ok, f"rc={rc_s}, status={out_s}")

    # TEST 3: Syslog-NG severity & keyword filter isolates EXACT 2 critical alerts into critical-alerts.log
    _, crit_out = dexec(cids["Syslog-NG-Hub"], "cat /var/log/secops/critical-alerts.log 2>/dev/null || true")
    (CAP_DIR / "critical-alerts.log").write_text(crit_out + "\n")
    crit_lines = [ln for ln in crit_out.splitlines() if ln.strip()]
    t3_ok = len(crit_lines) == 2 and ("PRIV_ESC" in crit_out) and ("BGP_HIJACK" in crit_out) and ("heartbeat" not in crit_out)
    rec("T3_CRITICAL_ALERT_FILTER_ISOLATED", t3_ok, f"critical_lines={len(crit_lines)} (expected 2: PRIV_ESC + BGP_HIJACK)")

    # TEST 4: Auth facility filter isolates EXACT 2 authpriv events into auth-audit.log
    _, auth_out = dexec(cids["Syslog-NG-Hub"], "cat /var/log/secops/auth-audit.log 2>/dev/null || true")
    (CAP_DIR / "auth-audit.log").write_text(auth_out + "\n")
    auth_lines = [ln for ln in auth_out.splitlines() if ln.strip()]
    t4_ok = len(auth_lines) == 2 and ("SSH_FAIL" in auth_out) and ("Accepted publickey" in auth_out)
    rec("T4_AUTH_AUDIT_FILTER_ISOLATED", t4_ok, f"auth_lines={len(auth_lines)} (expected 2 authpriv events)")

    # TEST 5: format-json SIEM sink contains EXACT 5 valid JSONL records from 10.82.10.10 & ZERO forged WAN entries!
    _, json_out = dexec(cids["Syslog-NG-Hub"], "cat /var/log/secops/siem-events.jsonl 2>/dev/null || true")
    (CAP_DIR / "siem-events.jsonl").write_text(json_out + "\n")
    parsed = [json.loads(ln) for ln in json_out.splitlines() if ln.strip()]
    forged = [r for r in parsed if "FORGED_WAN_ALERT" in json.dumps(r) or r.get("src_ip") == "10.82.30.10"]
    all_from_prod = len(parsed) == 5 and all(r.get("src_ip") == "10.82.10.10" for r in parsed)
    t5_ok = all_from_prod and len(forged) == 0
    rec("T5_SIEM_JSONL_5_VALID_ZERO_WAN_FORGERY", t5_ok, f"json_records={len(parsed)}, forged_wan={len(forged)}, src_ip_verified={all_from_prod}")

    # TEST 6: Wire PCAP proves live TCP/514 log delivery on eth1 with zero WAN-Spoofer packets
    time.sleep(1.0)
    dexec(cids["Edge-FRR-FW"], "killall -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "syslog-ng-siem.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/syslog-ng.pcap", str(pcap_local)], check=True)
    _, p514_s = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/syslog-ng.pcap tcp port 514 2>/dev/null | wc -l")
    _, pwan_s = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/syslog-ng.pcap host 10.82.30.10 2>/dev/null | wc -l")
    p514 = int(p514_s.strip()) if p514_s.strip().isdigit() else 0
    pwan = int(pwan_s.strip()) if pwan_s.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    t6_ok = p514 >= 10 and pcap_bytes > 1000 and pwan == 0
    rec("T6_WIRE_PCAP_TCP_514_ZERO_WAN", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_514_pkts={p514}, wan_wire_pkts={pwan}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
