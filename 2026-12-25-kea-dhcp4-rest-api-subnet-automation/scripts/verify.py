#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for ISC Kea DHCPv4 & Control-Agent REST API Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-kea-dhcp4-rest-api-subnet-automation")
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


def kea_api(ctrl_cid: str, payload: dict) -> list:
    body = json.dumps(payload).replace("'", "'\\''")
    raw = dexec(ctrl_cid, f"curl -sS -X POST -H 'Content-Type: application/json' -d '{body}' http://172.16.54.10:8000/")
    return json.loads(raw)


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    ctrl = cids["NetAuto-Controller"]
    guest = cids["Guest-Untrusted"]
    fw = cids["Edge-FRR-FW"]
    kea = cids["Kea-DHCP-Server"]
    cli_dyn = cids["DHCP-Client-Dyn"]
    cli_res = cids["DHCP-Client-Static"]

    ver = dexec(kea, "kea-dhcp4 -v 2>&1 | head -n 1")
    print("=== ISC Kea DHCPv4 Subnet Pool & Control-Agent REST API Automation — Live Verification ===")
    print(f"Tool: ISC Kea {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth1 (captures L2 broadcast DHCPv4 DORA UDP 67/68 + TCP/8000 REST API!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/kea-dhcp4.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/kea-dhcp4.pcap 'port 67 or port 68 or port 8000' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & Guest-Untrusted -> Kea Control Agent (:8000) DROPPED by Edge-FRR-FW!
    oob_ctrl = dexec(ctrl, "ip -br link show eth1")
    oob_kea = dexec(kea, "ip -br link show eth1")
    guest_res = dexec(guest, "curl -sf --max-time 2 -X POST -H 'Content-Type: application/json' -d '{\"command\":\"version-get\",\"service\":[\"dhcp4\"]}' http://172.16.54.10:8000/ >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_api = any("dpt:8000" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_ctrl and "DOWN" in oob_kea and guest_res == "BLOCKED" and drop_api)
    summary["check1"] = {"oob_down": ("DOWN" in oob_ctrl and "DOWN" in oob_kea), "guest_api_8000": guest_res, "fw_drop_8000": drop_api}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops Guest -> Kea Control Agent (:8000)!")
    print(f"    OOB-ctrl={oob_ctrl} | guest_8000={guest_res} | fw_drop_8000={drop_api}")
    if c1:
        passed += 1

    # CHECK 2: NetAuto-Controller inspects live Kea config via HTTP REST API (:8000 config-get)!
    cfg_resp = kea_api(ctrl, {"command": "config-get", "service": ["dhcp4"]})
    (CAP_DIR / "kea-config-get.json").write_text(json.dumps(cfg_resp, indent=2) + "\n")
    subnets = cfg_resp[0].get("arguments", {}).get("Dhcp4", {}).get("subnet4", [])
    c2 = (cfg_resp[0].get("result") == 0 and any(s.get("subnet") == "172.16.54.0/24" for s in subnets))
    summary["check2"] = {"api_result": cfg_resp[0].get("result"), "subnets": [s.get("subnet") for s in subnets]}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — NetAuto-Controller verified live subnet 172.16.54.0/24 via Kea REST API (:8000)!")
    print(f"    result={cfg_resp[0].get('result')} | subnets={[s.get('subnet') for s in subnets]}")
    if c2:
        passed += 1

    # CHECK 3: DHCP-Client-Dyn acquires dynamic pool lease (172.16.54.100–150) via live DORA & pings NetAuto-Controller!
    dexec(cli_dyn, "ip addr flush dev eth0 && udhcpc -q -n -i eth0 >/tmp/udhcpc.log 2>&1 || true")
    dyn_ip = dexec(cli_dyn, "ip -4 -o addr show eth0 | awk '{print $4}'").split("/")[0]
    dyn_gw = dexec(cli_dyn, "ip route show default | awk '{print $3}'")
    ping_ok = (" 0% packet loss" in dexec(cli_dyn, "ping -c 2 -W 2 10.54.10.10"))
    c3 = (dyn_ip.startswith("172.16.54.1") and dyn_gw == "172.16.54.1" and ping_ok)
    summary["check3"] = {"dyn_ip": dyn_ip, "dyn_gw": dyn_gw, "routed_ping_netauto_ok": ping_ok}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — DHCP-Client-Dyn acquired dynamic lease {dyn_ip} (gw {dyn_gw}) & pinged NetAuto!")
    print(f"    dyn_ip={dyn_ip} | dyn_gw={dyn_gw} | routed_ping_netauto={ping_ok}")
    if c3:
        passed += 1

    # CHECK 4: DHCP-Client-Static (MAC 02:54:54:00:00:22) acquires exact MAC-reserved IP 172.16.54.222!
    dexec(cli_res, "ip addr flush dev eth0 && udhcpc -q -n -i eth0 >/tmp/udhcpc.log 2>&1 || true")
    res_ip = dexec(cli_res, "ip -4 -o addr show eth0 | awk '{print $4}'").split("/")[0]
    res_mac = dexec(cli_res, "cat /sys/class/net/eth0/address").lower()
    c4 = (res_ip == "172.16.54.222" and res_mac == "02:54:54:00:00:22")
    summary["check4"] = {"static_ip": res_ip, "static_mac": res_mac}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — DHCP-Client-Static received exact MAC reservation 172.16.54.222!")
    print(f"    static_mac={res_mac} | static_ip={res_ip}")
    if c4:
        passed += 1

    # CHECK 5: NetAuto-Controller queries Kea Control Agent statistic-get-all & verifies memfile leases CSV!
    stat_resp = kea_api(ctrl, {"command": "statistic-get-all", "service": ["dhcp4"]})
    (CAP_DIR / "kea-stats.json").write_text(json.dumps(stat_resp, indent=2) + "\n")
    args = stat_resp[0].get("arguments", {})
    disc = args.get("pkt4-discover-received", [[0]])[0][0]
    acks = args.get("pkt4-ack-sent", [[0]])[0][0]
    leases_csv = dexec(kea, "cat /var/lib/kea/kea-leases4.csv 2>/dev/null || true")
    (CAP_DIR / "kea-leases4.csv").write_text(leases_csv + "\n")
    c5 = (disc >= 2 and acks >= 2 and dyn_ip in leases_csv and "172.16.54.222" in leases_csv)
    summary["check5"] = {"pkt4_discover_received": disc, "pkt4_ack_sent": acks, "csv_has_both_leases": (dyn_ip in leases_csv and "172.16.54.222" in leases_csv)}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Kea REST API stats (discover={disc}, ack={acks}) & CSV verified both leases!")
    print(f"    pkt4_discover={disc} | pkt4_ack={acks} | leases_in_csv={dyn_ip in leases_csv and '172.16.54.222' in leases_csv}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP captures real DHCPv4 DORA (UDP 67/68) + Kea Control Agent REST API (TCP 8000)!
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "kea-dhcp4.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/kea-dhcp4.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/kea-dhcp4.pcap 2>/dev/null")
    lines = pcap_dump.splitlines()
    dhcp_pkts = sum(1 for ln in lines if ".67" in ln or ".68" in ln or "BOOTP" in ln)
    api_pkts = sum(1 for ln in lines if ".8000" in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(lines[:60]) + "\n")
    c6 = (len(pcap_bytes) > 2000 and dhcp_pkts >= 4 and api_pkts >= 15)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": len(lines), "dhcp_pkts": dhcp_pkts, "api_8000_pkts": api_pkts}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures live DHCPv4 DORA & Kea Control Agent REST API!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={len(lines)} | dhcp_pkts={dhcp_pkts} | api_8000={api_pkts}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "kea-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
