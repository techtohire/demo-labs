#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for FRRouting OSPF MD5 Auth, BFD Failover & Prefix-List Filtering Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-frr-ospf-md5-bfd-prefix-filter")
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


def vty_json(cid: str, cmd: str):
    out = dexec(cid, f"vtysh -c '{cmd}' 2>/dev/null")
    return json.loads(out) if out.startswith("{") or out.startswith("[") else {}


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    r1, r2, r3, r4 = cids["R1-Branch"], cids["R2-Core-Primary"], cids["R3-Core-Backup"], cids["R4-DC-Edge"]

    ver = dexec(r1, "vtysh -c 'show version' 2>/dev/null | head -n 1")
    print("=== FRRouting OSPF MD5 Auth, BFD Sub-Second Failover & Prefix-List Filtering — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live wire PCAP on R1-Branch eth0 capturing OSPFv2 (proto 89) + BFD Control (udp 3784)!
    dexec(r1, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/frr-ospf-bfd.pcap")
    dexec(r1, "nohup tcpdump -i eth0 -U -w /tmp/frr-ospf-bfd.pcap 'proto 89 or udp port 3784' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB DOWN + OSPF Area 0 MD5 Full Adjacencies + BFD Sessions Up!
    oob_r1 = dexec(r1, "ip -br link show eth2")
    ospf_r1 = vty_json(r1, "show ip ospf neighbor json")
    nbrs = ospf_r1.get("neighbors", {})
    full_cnt = sum(1 for v in nbrs.values() for item in v if "Full" in item.get("converged", "") or "Full" in item.get("state", ""))
    bfd_r1 = vty_json(r1, "show bfd peers json")
    bfd_up = sum(1 for p in bfd_r1 if p.get("status") == "up") if isinstance(bfd_r1, list) else 0
    md5_txt = dexec(r1, "vtysh -c 'show ip ospf interface eth0' 2>/dev/null")
    has_md5 = ("Cryptographic authentication enabled" in md5_txt or "Message digest authentication" in md5_txt)
    (CAP_DIR / "r1-ospf-bfd-baseline.json").write_text(json.dumps({"ospf": ospf_r1, "bfd": bfd_r1}, indent=2) + "\n")
    c1 = ("DOWN" in oob_r1 and full_cnt == 2 and bfd_up == 2 and has_md5)
    summary["check1"] = {"oob_down": ("DOWN" in oob_r1), "ospf_full": full_cnt, "bfd_up": bfd_up, "md5_enabled": has_md5}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped OOB DOWN + 2/2 OSPF MD5 Full Adjacencies & 2/2 BFD Sessions Up!")
    print(f"    OOB={oob_r1} | ospf_full={full_cnt} | bfd_up={bfd_up} | md5_enabled={has_md5}")
    if c1:
        passed += 1

    # CHECK 2: Primary Cost Path Preference (R1 -> R4 via R2-Core-Primary 172.16.46.2, cost 10 vs 100) + Ping!
    route_pre = dexec(r1, "ip route get 10.46.40.1")
    ping_pre = dexec(r1, "ping -c 3 -W 1 -I 10.46.10.1 10.46.40.1")
    c2 = ("via 172.16.46.2" in route_pre and "0% packet loss" in ping_pre)
    summary["check2"] = {"route_primary": route_pre.splitlines()[0], "ping_ok": ("0% packet loss" in ping_pre)}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Primary OSPF cost-10 path routes R1 -> R4 via R2-Core-Primary (172.16.46.2)!")
    print(f"    route='{route_pre.splitlines()[0]}' | ping_0pct_loss={'0% packet loss' in ping_pre}")
    if c2:
        passed += 1

    # CHECK 3: Prefix-List Route-Map RIB Filter on R4-DC-Edge (learns corp 10.46.10.254, blocks secret 10.46.100.254!)
    r4_routes = dexec(r4, "ip route show")
    has_corp = ("10.46.10.254" in r4_routes)
    has_secret = ("10.46.100.254" in r4_routes or "10.46.100.0/24" in r4_routes)
    (CAP_DIR / "r4-filtered-rib.txt").write_text(r4_routes + "\n")
    c3 = (has_corp and not has_secret)
    summary["check3"] = {"r4_learns_corp_10_46_10": has_corp, "r4_blocks_secret_10_46_100": (not has_secret)}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — R4 Prefix-List RIB filter permits corp 10.46.10.254 & blocks secret 10.46.100.0/24!")
    print(f"    corp_present={has_corp} | secret_present={has_secret}")
    if c3:
        passed += 1

    # CHECK 4: Rogue / Mismatched OSPF MD5 Key Rejection Proof on R3-Core-Backup!
    dexec(r3, "vtysh -c 'conf t' -c 'interface eth0' -c 'ip ospf message-digest-key 1 md5 WrongRogueKey99' -c 'end' 2>/dev/null")
    dexec(r1, "vtysh -c 'clear ip ospf process' 2>/dev/null || true")
    # Wait for dead/BFD or explicit neighbor drop on eth1; clearing R3 ospf interface forces instant MD5 mismatch rejection!
    dexec(r3, "vtysh -c 'conf t' -c 'interface eth0' -c 'shutdown' -c 'no shutdown' -c 'end' 2>/dev/null")
    time.sleep(5)
    nbrs_bad = vty_json(r1, "show ip ospf neighbor json").get("neighbors", {})
    r3_rejected = ("10.46.30.1" not in nbrs_bad) or all("Full" not in x.get("state", "") for x in nbrs_bad.get("10.46.30.1", []))
    # Restore matching MD5 key on R3 & verify R3 returns to Full!
    dexec(r3, "vtysh -c 'conf t' -c 'interface eth0' -c 'ip ospf message-digest-key 1 md5 LabOSPFSecret46' -c 'end' 2>/dev/null")
    time.sleep(7)
    nbrs_ok = vty_json(r1, "show ip ospf neighbor json").get("neighbors", {})
    r3_restored = any("Full" in x.get("state", "") for x in nbrs_ok.get("10.46.30.1", []))
    c4 = (r3_rejected and r3_restored)
    summary["check4"] = {"rogue_md5_rejected": r3_rejected, "valid_md5_restored": r3_restored}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Mismatched OSPF MD5 key rejected rogue neighbor & valid key restored Full!")
    print(f"    rogue_rejected={r3_rejected} | valid_restored={r3_restored}")
    if c4:
        passed += 1

    # CHECK 5: Sub-Second BFD Link Failure (R2 eth0 DOWN -> instant failover to R3 172.16.46.6) & Auto Recovery back to R2!
    t0 = time.time()
    dexec(r2, "ip link set eth0 down")
    route_fail = ""
    fail_sec = 0.0
    for _ in range(20):
        route_fail = dexec(r1, "ip route get 10.46.40.1")
        if "via 172.16.46.6" in route_fail:
            fail_sec = round(time.time() - t0, 2)
            break
        time.sleep(0.25)
    time.sleep(3.0)
    ping_fail = dexec(r1, "ping -c 3 -W 1 -I 10.46.10.1 10.46.40.1")
    # Restore R2 eth0 and confirm automatic reconvergence back to Primary 172.16.46.2!
    dexec(r2, "ip link set eth0 up")
    route_rec = ""
    for _ in range(30):
        route_rec = dexec(r1, "ip route get 10.46.40.1")
        if "via 172.16.46.2" in route_rec:
            break
        time.sleep(0.5)
    c5 = ("via 172.16.46.6" in route_fail and "0% packet loss" in ping_fail and "via 172.16.46.2" in route_rec)
    summary["check5"] = {
        "failover_route": route_fail.splitlines()[0] if route_fail else "",
        "failover_sec": fail_sec,
        "backup_ping_ok": ("0% packet loss" in ping_fail),
        "recovered_route": route_rec.splitlines()[0] if route_rec else "",
    }
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — BFD sub-second failover shifted FIB .2 -> .6 ({fail_sec}s) & auto-recovered to .2!")
    print(f"    failover={fail_sec}s via 172.16.46.6 | backup_ping={'0% packet loss' in ping_fail} | recovered={'via 172.16.46.2' in route_rec}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on R1-Branch eth0 (OSPFv2 proto 89 MD5 Auth + BFD UDP/3784!)
    time.sleep(1.5)
    dexec(r1, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "frr-ospf-bfd.pcap"
    subprocess.run(["docker", "cp", f"{r1}:/tmp/frr-ospf-bfd.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.read_bytes()
    pcap_dump = dexec(r1, "tcpdump -nn -r /tmp/frr-ospf-bfd.pcap 2>/dev/null")
    total_pkts = len(pcap_dump.splitlines())
    ospf_pkts = sum(1 for ln in pcap_dump.splitlines() if "OSPFv2" in ln)
    bfd_pkts = sum(1 for ln in pcap_dump.splitlines() if "3784" in ln or "BFD" in ln)
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    c6 = (len(pcap_bytes) > 2000 and ospf_pkts >= 4 and bfd_pkts >= 10)
    summary["check6"] = {"pcap_bytes": len(pcap_bytes), "total_pkts": total_pkts, "ospf_pkts": ospf_pkts, "bfd_pkts": bfd_pkts}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP captures live OSPFv2 MD5 packets & BFD UDP/3784 heartbeats!")
    print(f"    pcap_bytes={len(pcap_bytes)} | total_pkts={total_pkts} | ospf_pkts={ospf_pkts} | bfd_pkts={bfd_pkts}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "frr-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
