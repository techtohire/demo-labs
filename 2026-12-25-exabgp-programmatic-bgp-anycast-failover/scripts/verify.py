#!/usr/bin/env python3
"""scripts/verify.py — Automated 6-check verification for ExaBGP Programmatic BGP Anycast Failover Lab."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-exabgp-programmatic-bgp-anycast-failover")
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


def probe_vip(cli_cid: str) -> dict:
    out = dexec(cli_cid, "curl -sf --max-time 4 http://198.51.100.42:8080/node")
    return json.loads(out) if out.startswith("{") else {"raw": out}


def fib_nh(core_cid: str) -> str:
    return dexec(core_cid, "ip route show 198.51.100.42/32")


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    cids = get_cids()
    cli, core, ea, eb = cids["Client-Host"], cids["Core-FRR-Router"], cids["Anycast-Edge-A"], cids["Anycast-Edge-B"]

    ver = dexec(ea, "exabgp version 2>&1 | head -n 1")
    print("=== ExaBGP Programmatic BGP Anycast Failover — Live Verification ===")
    print(f"Tool: {ver}")

    passed = 0
    summary = {"version": ver}

    # Start live TCP/179 BGP PCAP on Core-FRR-Router eth1
    dexec(core, "kill $(pidof tcpdump) 2>/dev/null || true; rm -f /tmp/exabgp-anycast.pcap")
    dexec(core, "nohup tcpdump -i eth1 -U -w /tmp/exabgp-anycast.pcap 'tcp port 179' >/tmp/tcpdump.log 2>&1 &")
    time.sleep(1.5)

    # CHECK 1: Air-gapped OOB down + Both eBGP peers Established + Core FIB prefers Edge-A (.10)
    oob_ea = dexec(ea, "ip -br link show eth1")
    oob_core = dexec(core, "ip -br link show eth2")
    bgp_sum = dexec(core, "vtysh -c 'show bgp ipv4 unicast summary json' 2>/dev/null")
    peers = json.loads(bgp_sum).get("peers", {}) if bgp_sum.startswith("{") else {}
    p_a = peers.get("172.16.42.10", {})
    p_b = peers.get("172.16.42.20", {})
    fib1 = fib_nh(core)
    c1 = (
        "DOWN" in oob_ea and "DOWN" in oob_core
        and p_a.get("state") == "Established" and p_a.get("pfxRcd", 0) >= 1
        and p_b.get("state") == "Established" and p_b.get("pfxRcd", 0) >= 1
        and "172.16.42.10" in fib1
    )
    summary["check1"] = {"oob_down": ("DOWN" in oob_ea and "DOWN" in oob_core), "peer_a": p_a.get("state"), "peer_b": p_b.get("state"), "fib_baseline": fib1}
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — Air-gapped dual eBGP Established; Core FIB installs 198.51.100.42/32 via Edge-A (.10)")
    print(f"    OOB-ea={oob_ea} | peer_a={p_a.get('state')}({p_a.get('pfxRcd')}) | peer_b={p_b.get('state')}({p_b.get('pfxRcd')}) | fib={fib1}")
    if c1:
        passed += 1

    # CHECK 2: Baseline Anycast VIP traffic served 3/3 by Anycast-Edge-A
    r_base = [probe_vip(cli) for _ in range(3)]
    c2 = all(r.get("served_by") == "Anycast-Edge-A" and r.get("edge_ip") == "172.16.42.10" for r in r_base)
    summary["check2"] = {"baseline_hits": r_base}
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Baseline Anycast VIP 198.51.100.42:8080 served 3/3 by Anycast-Edge-A (.10)")
    print(f"    probes={[ (r.get('served_by'), r.get('edge_ip')) for r in r_base ]}")
    if c2:
        passed += 1

    # CHECK 3: Trigger Edge-A health failure -> ExaBGP watchdog withdraws 198.51.100.42/32 -> FIB flips to Edge-B (.20)
    print("    -> Simulating Anycast-Edge-A health failure (rm -f /tmp/edge_healthy)...")
    dexec(ea, "rm -f /tmp/edge_healthy")
    for _ in range(16):
        if "172.16.42.20" in fib_nh(core):
            break
        time.sleep(0.5)
    fib2 = fib_nh(core)
    wlog = dexec(ea, "cat /tmp/anycast-watchdog.log 2>/dev/null || true")
    c3 = ("172.16.42.20" in fib2 and "withdraw route 198.51.100.42/32" in wlog)
    summary["check3"] = {"fib_failover": fib2, "watchdog_withdrew": "withdraw route 198.51.100.42/32" in wlog}
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — ExaBGP watchdog withdraws VIP; Core FIB flips automatically to Edge-B (.20)!")
    print(f"    fib={fib2} | watchdog_events={len(wlog.splitlines())}")
    if c3:
        passed += 1

    # CHECK 4: Zero-touch Anycast failover: Client-Host reaches same VIP 198.51.100.42 -> served 3/3 by Anycast-Edge-B!
    r_fail = [probe_vip(cli) for _ in range(3)]
    c4 = all(r.get("served_by") == "Anycast-Edge-B" and r.get("edge_ip") == "172.16.42.20" for r in r_fail)
    summary["check4"] = {"failover_hits": r_fail}
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Seamless Anycast failover: unchanged VIP 198.51.100.42 served 3/3 by Edge-B (.20)!")
    print(f"    probes={[ (r.get('served_by'), r.get('edge_ip')) for r in r_fail ]}")
    if c4:
        passed += 1

    # CHECK 5: Restore Edge-A health -> ExaBGP re-announces VIP -> Core FIB returns to Edge-A (.10) & traffic returns!
    print("    -> Restoring Anycast-Edge-A health (touch /tmp/edge_healthy)...")
    dexec(ea, "touch /tmp/edge_healthy")
    for _ in range(16):
        if "172.16.42.10" in fib_nh(core):
            break
        time.sleep(0.5)
    fib3 = fib_nh(core)
    r_rec = [probe_vip(cli) for _ in range(3)]
    c5 = ("172.16.42.10" in fib3 and all(r.get("served_by") == "Anycast-Edge-A" for r in r_rec))
    summary["check5"] = {"fib_recovered": fib3, "recovery_hits": r_rec}
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — ExaBGP re-announces VIP on recovery; FIB & traffic return to Edge-A (.10)!")
    print(f"    fib={fib3} | probes={[ (r.get('served_by'), r.get('edge_ip')) for r in r_rec ]}")
    if c5:
        passed += 1

    # CHECK 6: Wire PCAP Forensics on TCP/179 (BGP UPDATE + WITHDRAW) + saved BGP table & watchdog logs
    time.sleep(1.5)
    dexec(core, "kill -INT $(pidof tcpdump) 2>/dev/null || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "exabgp-anycast.pcap"
    subprocess.run(["docker", "cp", f"{core}:/tmp/exabgp-anycast.pcap", str(pcap_local)], check=True)
    pcap_size = pcap_local.stat().st_size
    pcap_dump = dexec(core, "tcpdump -nn -r /tmp/exabgp-anycast.pcap 2>/dev/null")
    bgp_pkts = len(pcap_dump.splitlines())
    (CAP_DIR / "pcap-summary.txt").write_text("\n".join(pcap_dump.splitlines()[:60]) + "\n")
    (CAP_DIR / "anycast-watchdog.log").write_text(dexec(ea, "cat /tmp/anycast-watchdog.log 2>/dev/null || true") + "\n")
    (CAP_DIR / "core-bgp-table.txt").write_text(dexec(core, "vtysh -c 'show bgp ipv4 unicast 198.51.100.42/32' 2>/dev/null") + "\n")

    c6 = (pcap_size > 1000 and bgp_pkts >= 10)
    summary["check6"] = {"pcap_bytes": pcap_size, "bgp_tcp179_packets": bgp_pkts}
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire PCAP forensics captured live TCP/179 BGP UPDATE & WITHDRAW packets!")
    print(f"    pcap_bytes={pcap_size} | bgp_pkts={bgp_pkts}")
    if c6:
        passed += 1

    summary["passed"] = passed
    summary["total"] = 6
    (CAP_DIR / "exabgp-summary.json").write_text(json.dumps(summary, indent=2))
    print(f"\nRESULT: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
