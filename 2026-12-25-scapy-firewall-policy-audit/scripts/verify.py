#!/usr/bin/env python3
"""Automated end-to-end verification for the Scapy Firewall Policy & uRPF Audit GNS3 lab.

Verifies:
  1. OSPF Area 0 FULL adjacency between Perimeter-FW and Corp-R1
  2. Legitimate DMZ-App -> Corp-DB TCP/5432 backend flow allowed (Rule 30)
  3. All 8 Scapy packet-level firewall ACL, stateful-invalid, strict uRPF, and L3 TTL checks
  4. Live nftables rule counters on Perimeter-FW confirming strict uRPF & invalid-state drops

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import subprocess
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-scapy-firewall-policy-audit")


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


def main():
    pid, c = get_containers()
    print(f"=== Verifying {PROJECT_NAME} ({pid}) ===\n")
    ok_all = True

    # 1. OSPF FULL adjacency
    ospf = dexec(c["Corp-R1"], "vtysh -c 'show ip ospf neighbor'").stdout
    ospf_ok = "Full/" in ospf and "10.255.255.30" in ospf
    print(f"[{'PASS' if ospf_ok else 'FAIL'}] OSPF Area 0 Adjacency (Corp-R1 <-> Perimeter-FW): Full={ospf_ok}")
    ok_all = ok_all and ospf_ok

    # 2. Authorized DMZ-App -> Corp-DB TCP/5432 backend flow allowed (Rule 30)
    dmz_db = dexec(
        c["DMZ-App"],
        "python3 -c \"import socket; s=socket.create_connection(('10.30.40.10', 5432), timeout=3); s.close(); print('CONNECTED')\"",
    )
    dmz_db_ok = dmz_db.returncode == 0 and "CONNECTED" in dmz_db.stdout
    print(f"[{'PASS' if dmz_db_ok else 'FAIL'}] Zone Policy Rule 30 (DMZ-App -> Corp-DB TCP/5432 Allowed): {dmz_db.stdout.strip() or dmz_db.stderr.strip()}")
    ok_all = ok_all and dmz_db_ok

    # Reset nftables counters before running Scapy audit so drop counters reflect this exact run
    dexec(c["Perimeter-FW"], "/root/Perimeter-FW-nftables.sh")

    # 3. Run 8-check Scapy packet audit
    print("")
    scapy_res = subprocess.run(
        ["docker", "exec", c["Scapy-Auditor"], "python3", "/opt/scapy-audit/scapy_firewall_audit.py",
         "--json", "/opt/scapy-audit/scapy-audit-report.json"],
    )
    ok_all = ok_all and (scapy_res.returncode == 0)

    # 4. Inspect Perimeter-FW nftables counters proving uRPF, invalid-state, admin-port, and WAN->Corp drops
    nft_out = dexec(c["Perimeter-FW"], "nft list ruleset").stdout
    print("\n=== PERIMETER-FW NFTABLES HIT COUNTERS ===")
    for line in nft_out.splitlines():
        if "counter packets" in line:
            print(" ", line.strip())
    urpf_hit = "fib saddr . iif oif 0 counter packets" in nft_out and "fib saddr . iif oif 0 counter packets 0 " not in nft_out
    inv_hit = "ct state invalid counter packets" in nft_out and "ct state invalid counter packets 0 " not in nft_out
    counters_ok = urpf_hit and inv_hit
    print(f"\n[{'PASS' if counters_ok else 'FAIL'}] Perimeter-FW Hardware/Kernel Drop Counters: uRPF_hit={urpf_hit}, invalid_state_hit={inv_hit}")
    ok_all = ok_all and counters_ok

    print(f"\n=== OVERALL VERIFICATION: {'PASSED' if ok_all else 'FAILED'} ===")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
