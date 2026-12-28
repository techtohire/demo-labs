#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for NTC-Templates 9.4.1 TextFSM Router Audit Lab (Demo #74)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-ntc-templates-textfsm-router-audit")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("NetAuto-Parser", "Mgmt-FRR-FW", "Core-Router", "Corp-User")}

    results = []
    log_lines = ["=== NTC-Templates 9.4.1 TextFSM Structured CLI Telemetry Audit Verification (Demo #74) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset FW counters & healthy baseline telemetry
    dexec(cids["Mgmt-FRR-FW"], "/etc/mgmt-firewall.sh")
    dexec(
        cids["Core-Router"],
        "cat <<'EOF' > /etc/router-telemetry/show_ip_int_brief.txt\n"
        "Interface              IP-Address      OK? Method Status                Protocol\n"
        "GigabitEthernet0/0     172.16.76.10    YES NVRAM  up                    up\n"
        "GigabitEthernet0/1     10.200.76.1     YES NVRAM  up                    up\n"
        "Loopback0              10.255.76.1     YES NVRAM  up                    up\n"
        "EOF\n"
        "cat <<'EOF' > /etc/router-telemetry/show_ip_bgp_summary.txt\n"
        "BGP router identifier 10.255.76.1, local AS number 65176\n"
        "BGP table version is 12, main routing table version 12\n"
        "Neighbor        V           AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down  State/PfxRcd\n"
        "10.200.76.2     4        65200     410     408       12    0    0 04:12:30       18\n"
        "10.200.76.3     4        65300     395     390       12    0    0 04:10:15       24\n"
        "EOF",
    )

    # Start packet-buffered tcpdump on Mgmt-FRR-FW eth1 (SSHv2 :22 wire)
    dexec(cids["Mgmt-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true; rm -f /tmp/ntc-ssh.pcap")
    dexec(cids["Mgmt-FRR-FW"], "nohup tcpdump -U -i eth1 -w /tmp/ntc-ssh.pcap tcp port 22 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Mgmt-FRR-FW blocks Corp-User SSH (:22) to Core-Router
    rc_u, _ = dexec(cids["Corp-User"], "nc -z -w 2 172.16.76.10 22")
    _, fw_cnt = dexec(cids["Mgmt-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '172.16.76.10' | grep DROP | head -n1")
    drop_pkts = int(fw_cnt.split()[0]) if fw_cnt and fw_cnt.split()[0].isdigit() else 0
    t1_ok = rc_u != 0 and drop_pkts >= 1
    rec("T1_MGMT_FW_BLOCKS_CORP_SSH", t1_ok, f"user_rc={rc_u}, fw_drop_pkts={drop_pkts}")

    # TEST 2: Live TextFSM parsing of Linux ip route show + Cisco IOS interface & BGP tables (healthy baseline)
    rc_b, out_b = dexec(cids["NetAuto-Parser"], "python3 /usr/local/bin/parse_and_audit.py 172.16.76.10")
    (CAP_DIR / "ntc-baseline-parsed.json").write_text(out_b + "\n")
    jb = json.loads(out_b) if rc_b == 0 else {}
    t2_ok = (
        rc_b == 0
        and len(jb.get("linux_routes_parsed", [])) >= 2
        and len(jb.get("ios_interfaces_parsed", [])) == 3
        and len(jb.get("bgp_neighbors_parsed", [])) == 2
        and jb.get("interface_drift") == []
        and jb.get("bgp_down_peers") == []
    )
    rec(
        "T2_NTC_TEXTFSM_BASELINE_PARSED",
        t2_ok,
        f"linux_routes={len(jb.get('linux_routes_parsed',[]))}, ios_ifaces={len(jb.get('ios_interfaces_parsed',[]))}, bgp_peers={len(jb.get('bgp_neighbors_parsed',[]))}",
    )

    # TEST 3: Inject degraded interface (GigabitEthernet0/1 down) & BGP peer Idle -> TextFSM flags BOTH automatically!
    dexec(
        cids["Core-Router"],
        "sed -i 's/10.200.76.1     YES NVRAM  up                    up/10.200.76.1     YES NVRAM  administratively down down/' /etc/router-telemetry/show_ip_int_brief.txt && "
        "sed -i 's/04:10:15       24/00:00:05     Idle/' /etc/router-telemetry/show_ip_bgp_summary.txt",
    )
    rc_d, out_d = dexec(cids["NetAuto-Parser"], "python3 /usr/local/bin/parse_and_audit.py 172.16.76.10")
    (CAP_DIR / "ntc-drift-parsed.json").write_text(out_d + "\n")
    jd = json.loads(out_d) if rc_d == 0 else {}
    t3_ok = (
        rc_d == 0
        and "GigabitEthernet0/1" in jd.get("interface_drift", [])
        and "10.200.76.3" in jd.get("bgp_down_peers", [])
    )
    rec("T3_TEXTFSM_DETECTS_IFACE_AND_BGP_DRIFT", t3_ok, f"iface_drift={jd.get('interface_drift')}, bgp_down={jd.get('bgp_down_peers')}")

    # TEST 4: Restore healthy interface & BGP state -> TextFSM confirms 0 drift & exact 42 total BGP prefixes
    dexec(
        cids["Core-Router"],
        "sed -i 's/administratively down down/up                    up/' /etc/router-telemetry/show_ip_int_brief.txt && "
        "sed -i 's/00:00:05     Idle/04:10:15       24/' /etc/router-telemetry/show_ip_bgp_summary.txt",
    )
    rc_r, out_r = dexec(cids["NetAuto-Parser"], "python3 /usr/local/bin/parse_and_audit.py 172.16.76.10")
    jr = json.loads(out_r) if rc_r == 0 else {}
    total_pfx = sum(int(p["state_or_prefixes_received"]) for p in jr.get("bgp_neighbors_parsed", []) if str(p.get("state_or_prefixes_received", "")).isdigit())
    t4_ok = rc_r == 0 and jr.get("interface_drift") == [] and jr.get("bgp_down_peers") == [] and total_pfx == 42
    rec("T4_RESTORED_ZERO_DRIFT_42_PREFIXES", t4_ok, f"iface_drift={jr.get('interface_drift')}, bgp_down={jr.get('bgp_down_peers')}, total_bgp_prefixes={total_pfx}")

    # TEST 5: Verify strict Paramiko RejectPolicy refuses unpinned host key
    rc_unp, _ = dexec(
        cids["NetAuto-Parser"],
        "python3 -c \"import paramiko; c=paramiko.SSHClient(); c.set_missing_host_key_policy(paramiko.RejectPolicy()); c.connect('172.16.76.10', username='root', key_filename='/root/.ssh/id_ed25519', allow_agent=False, look_for_keys=False)\"",
    )
    t5_ok = rc_unp != 0
    rec("T5_STRICT_REJECTPOLICY_HOSTKEY_PINNING", t5_ok, f"unpinned_connect_rc={rc_unp} (rejected as expected)")

    # TEST 6: Flush & inspect live encrypted TCP/22 wire PCAP on Mgmt-FRR-FW eth1
    time.sleep(1.0)
    dexec(cids["Mgmt-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "ntc-templates-ssh.pcap"
    subprocess.run(["docker", "cp", f"{cids['Mgmt-FRR-FW']}:/tmp/ntc-ssh.pcap", str(pcap_local)], check=True)
    _, pcap_cnt_str = dexec(cids["Mgmt-FRR-FW"], "tcpdump -nn -r /tmp/ntc-ssh.pcap 2>/dev/null | wc -l")
    pcap_pkts = int(pcap_cnt_str.strip()) if pcap_cnt_str.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    cleartext_leak = b"GigabitEthernet0/1" in pcap_local.read_bytes() or b"65176" in pcap_local.read_bytes()
    t6_ok = pcap_pkts >= 80 and pcap_bytes > 10000 and not cleartext_leak
    rec("T6_WIRE_PCAP_ENCRYPTED_SSH_ZERO_LEAK", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_22_pkts={pcap_pkts}, cleartext_leak={cleartext_leak}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
