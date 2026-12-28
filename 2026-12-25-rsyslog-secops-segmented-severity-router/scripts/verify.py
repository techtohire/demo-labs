#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Rsyslog 8.2204.1 SecOps Multi-Severity Router (Demo #72)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-rsyslog-secops-segmented-severity-router")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Prod-App", "Edge-FRR-FW", "Rsyslog-SecOps-Hub", "WAN-Spoofer")}

    results = []
    log_lines = ["=== Rsyslog 8.2204.1 SecOps Multi-Severity Router & Anti-Spoof Verification (Demo #72) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset logs & firewall counters
    dexec(cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Rsyslog-SecOps-Hub"], "killall rsyslogd 2>/dev/null || true; rm -rf /var/log/secops/* /var/run/rsyslogd.pid && rsyslogd -x -f /etc/rsyslog.conf -i /var/run/rsyslogd.pid")
    time.sleep(0.8)

    # Start packet-buffered tcpdump on Edge-FRR-FW eth1 (TCP/514 syslog wire)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true; rm -f /tmp/rsyslog-514.pcap")
    dexec(cids["Edge-FRR-FW"], "nohup tcpdump -U -i eth1 -w /tmp/rsyslog-514.pcap tcp port 514 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Edge-FRR-FW blocks WAN-Spoofer forged syslog injection on TCP/514
    rc_wan, _ = dexec(
        cids["WAN-Spoofer"],
        "printf '<82>Dec 26 10:00:00 wan-spoof sshd[999]: FORGED_WAN_SYSLOG_72\\n' | nc -w 2 172.16.74.10 514",
    )
    _, fw_cnt = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep 'dpt:514' | grep DROP | head -n1")
    drop_pkts = int(fw_cnt.split()[0]) if fw_cnt and fw_cnt.split()[0].isdigit() else 0
    t1_ok = rc_wan != 0 and drop_pkts >= 1
    rec("T1_EDGE_FW_BLOCKS_WAN_SYSLOG_SPOOF", t1_ok, f"wan_rc={rc_wan}, drop_pkts={drop_pkts}, rule='{fw_cnt}'")

    # TEST 2: Authorized Prod-App ships mixed-severity RFC 3164/5424 syslog over TCP/514
    # <82> = authpriv(10)*8 + crit(2) = 82; <86> = authpriv(10)*8 + info(6) = 86; <131> = local0(16)*8 + err(3) = 131; <14> = user(1)*8 + info(6) = 14
    send_cmd = (
        "python3 -c \""
        "import socket, time; "
        "msgs=["
        "'<82>Dec 26 10:01:01 prod-app sshd[101]: CRIT_ROOT_LOGIN_FAIL_72\\n',"
        "'<131>Dec 26 10:01:02 prod-app secmon[202]: ERR_FIREWALL_TAMPER_72\\n',"
        "'<86>Dec 26 10:01:03 prod-app sshd[103]: INFO_KEY_AUTH_OK_72\\n',"
        "'<14>Dec 26 10:01:04 prod-app app[304]: USER_HEALTH_HEARTBEAT_72\\n'"
        "]; "
        "s=socket.create_connection(('172.16.74.10',514),timeout=5); "
        "[ (s.sendall(m.encode()), time.sleep(0.15)) for m in msgs ]; s.close()\""
    )
    rc_send, out_send = dexec(cids["Prod-App"], send_cmd)
    time.sleep(2.5)
    t2_ok = rc_send == 0
    rec("T2_PROD_APP_TCP514_SYSLOG_SENT", t2_ok, f"rc={rc_send}, events_sent=4 (crit, err, authpriv-info, user-info)")

    # TEST 3: Rsyslog severity routing isolates ONLY crit/err into critical.log (zero info noise!)
    _, crit_log = dexec(cids["Rsyslog-SecOps-Hub"], "cat /var/log/secops/critical.log 2>/dev/null || true")
    (CAP_DIR / "critical.log").write_text(crit_log + "\n")
    t3_ok = (
        "CRIT_ROOT_LOGIN_FAIL_72" in crit_log
        and "ERR_FIREWALL_TAMPER_72" in crit_log
        and "INFO_KEY_AUTH_OK_72" not in crit_log
        and "USER_HEALTH_HEARTBEAT_72" not in crit_log
        and "host=10.74.10.10" in crit_log
    )
    rec("T3_RSYSLOG_CRITICAL_SEVERITY_ROUTING", t3_ok, f"crit_lines={len([l for l in crit_log.splitlines() if l.strip()])}, info_excluded={('USER_HEALTH_HEARTBEAT_72' not in crit_log)}")

    # TEST 4: Rsyslog facility routing isolates authpriv + local0 into audit.log (excludes user facility!)
    _, audit_log = dexec(cids["Rsyslog-SecOps-Hub"], "cat /var/log/secops/audit.log 2>/dev/null || true")
    (CAP_DIR / "audit.log").write_text(audit_log + "\n")
    t4_ok = (
        "CRIT_ROOT_LOGIN_FAIL_72" in audit_log
        and "ERR_FIREWALL_TAMPER_72" in audit_log
        and "INFO_KEY_AUTH_OK_72" in audit_log
        and "USER_HEALTH_HEARTBEAT_72" not in audit_log
    )
    rec("T4_RSYSLOG_FACILITY_AUDIT_ROUTING", t4_ok, f"audit_lines={len([l for l in audit_log.splitlines() if l.strip()])}, user_facility_excluded={('USER_HEALTH_HEARTBEAT_72' not in audit_log)}")

    # TEST 5: Catch-all archive captures all 4 authorized events & ZERO forged WAN syslog lines
    _, all_log = dexec(cids["Rsyslog-SecOps-Hub"], "cat /var/log/secops/all.log 2>/dev/null || true")
    (CAP_DIR / "all.log").write_text(all_log + "\n")
    all_lines = [l for l in all_log.splitlines() if l.strip()]
    t5_ok = (
        len(all_lines) == 4
        and "USER_HEALTH_HEARTBEAT_72" in all_log
        and "FORGED_WAN_SYSLOG_72" not in all_log
    )
    rec("T5_ALL_ARCHIVE_COMPLETE_ZERO_FORGED", t5_ok, f"all_lines={len(all_lines)}/4, forged_wan_present={'FORGED_WAN_SYSLOG_72' in all_log}")

    # TEST 6: Flush & verify live TCP/514 wire PCAP on Edge-FRR-FW eth1
    time.sleep(1.0)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "rsyslog-secops-tcp514.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/rsyslog-514.pcap", str(pcap_local)], check=True)
    _, pcap_cnt_str = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/rsyslog-514.pcap 2>/dev/null | wc -l")
    pcap_pkts = int(pcap_cnt_str.strip()) if pcap_cnt_str.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    t6_ok = pcap_pkts >= 8 and pcap_bytes > 500
    rec("T6_WIRE_PCAP_TCP514_CAPTURED", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_514_pkts={pcap_pkts}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
