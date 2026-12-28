#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for Unbound Threat Sinkhole & mTLS unbound-control Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-unbound-rpz-sinkhole-control-automation")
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


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    ctrl, fw, unb, cli = cids["NetAuto-Controller"], cids["Edge-FRR-FW"], cids["DMZ-Unbound"], cids["Corp-Client"]

    ver = dexec(unb, "unbound -V 2>&1 | head -n 1")
    print("=== NLnet Labs Unbound DNS Sinkhole & mTLS unbound-control Automation — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on Edge-FRR-FW eth1 (captures mTLS TCP/8953 remote-control + UDP/53 DNS!)
    dexec(fw, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/unbound-control.pcap")
    dexec(fw, "nohup tcpdump -i eth1 -U -w /tmp/unbound-control.pcap 'port 53 or port 8953' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN & Corp-Client -> Unbound Control (:8953) DROPPED by Edge-FRR-FW!
    oob_ctrl = dexec(ctrl, "ip -br link show eth1")
    oob_unb = dexec(unb, "ip -br link show eth1")
    cli_8953 = dexec(cli, "curl -sf --max-time 2 https://172.16.59.10:8953/ -k >/dev/null 2>&1 && echo OPEN || echo BLOCKED")
    fw_drops = dexec(fw, "iptables-nft -L FORWARD -vnx")
    drop_8953 = any("dpt:8953" in ln and "DROP" in ln and int(ln.split()[0]) >= 1 for ln in fw_drops.splitlines())
    c1 = ("DOWN" in oob_ctrl and "DOWN" in oob_unb and cli_8953 == "BLOCKED" and drop_8953)
    summary["check1"] = {"oob_down": ("DOWN" in oob_ctrl and "DOWN" in oob_unb), "client_8953": cli_8953, "fw_drop_8953": drop_8953}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped lab & Edge-FRR-FW drops Corp-Client -> Unbound Control (:8953)!")
    print(f"    OOB-ctrl={oob_ctrl} | client_8953={cli_8953} | fw_drop_8953={drop_8953}")
    if c1:
        passed += 1

    # CHECK 2: Baseline DNS Resolution (portal.corp.lab -> .59.100) & Threat Sinkhole (c2.malware.lab -> NXDOMAIN)!
    portal_ip = dexec(cli, "dig @172.16.59.10 portal.corp.lab +short +time=2 +tries=1")
    c2_dig = dexec(cli, "dig @172.16.59.10 c2.malware.lab +time=2 +tries=1")
    c2_nxd = ("status: NXDOMAIN" in c2_dig)
    c2 = (portal_ip == "172.16.59.100" and c2_nxd)
    summary["check2"] = {"portal_corp_lab": portal_ip, "c2_malware_nxdomain": c2_nxd}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Baseline DNS resolved portal.corp.lab ({portal_ip}) & sinkholed c2.malware.lab (NXDOMAIN)!")
    if c2:
        passed += 1

    # CHECK 3: NetAuto-Controller authenticates over mTLS TCP/8953 via unbound-control status!
    st = dexec(ctrl, "unbound-control -c /etc/unbound/ctrl.conf status")
    (CAP_DIR / "unbound-status.txt").write_text(st + "\n")
    c3 = ("is running" in st and "version:" in st)
    summary["check3"] = {"mtls_control_status_ok": c3}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — NetAuto-Controller authenticated over mTLS (:8953) via unbound-control status!")
    if c3:
        passed += 1

    # CHECK 4: Zero-Reload Dynamic Automation — Inject canary.corp.lab (.59.201) & Sinkhole zero-day.evil.lab LIVE!
    add_ok = dexec(ctrl, 'unbound-control -c /etc/unbound/ctrl.conf local_data "canary.corp.lab. 60 IN A 172.16.59.201"')
    blk_ok = dexec(ctrl, 'unbound-control -c /etc/unbound/ctrl.conf local_zone "zero-day.evil.lab." always_nxdomain')
    canary_ip = dexec(cli, "dig @172.16.59.10 canary.corp.lab +short +time=2 +tries=1")
    zday_nxd = ("status: NXDOMAIN" in dexec(cli, "dig @172.16.59.10 zero-day.evil.lab +time=2 +tries=1"))
    c4 = (add_ok == "ok" and blk_ok == "ok" and canary_ip == "172.16.59.201" and zday_nxd)
    summary["check4"] = {"canary_ip": canary_ip, "zero_day_sinkholed_nxdomain": zday_nxd}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Zero-reload mTLS pushed canary.corp.lab ({canary_ip}) & sinkholed zero-day.evil.lab!")
    if c4:
        passed += 1

    # CHECK 5: NetAuto-Controller pulls live stats_noreset verifying total.num.queries >= 4!
    stats = dexec(ctrl, "unbound-control -c /etc/unbound/ctrl.conf stats_noreset")
    (CAP_DIR / "unbound-stats.txt").write_text(stats + "\n")
    q_line = next((ln for ln in stats.splitlines() if ln.startswith("total.num.queries=")), "total.num.queries=0")
    total_q = int(q_line.split("=")[1])
    c5 = (total_q >= 4)
    summary["check5"] = {"total_num_queries": total_q}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — unbound-control stats_noreset reported live DNS telemetry (total.num.queries={total_q})!")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on Edge-FRR-FW eth1 (mTLS TCP/8953 + UDP/53 DNS!)
    time.sleep(1)
    dexec(fw, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "unbound-control.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/unbound-control.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(fw, "tcpdump -nn -r /tmp/unbound-control.pcap 2>/dev/null")
    lines = pcap_dump.splitlines()
    p8953 = sum(1 for ln in lines if ".8953" in ln)
    p53 = sum(1 for ln in lines if ".53:" in ln or ".53 " in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(lines[:60]) + "\n")
    c6 = (len(pcap_bytes) > 5000 and p8953 >= 25 and p53 >= 8)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": len(lines), "mtls_8953_pkts": p8953, "dns_53_pkts": p53}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures live mTLS :8953 control & UDP/53 DNS flows!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={len(lines)} | p8953={p8953} | p53={p53}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "unbound-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
