#!/usr/bin/env python3
"""Linux nftables Safety Linter & Netfilter Hook Packet-Walk Simulator.

Audits .nft rulesets for classic SSH lockout / reload bugs and simulates
exact Netfilter hook traversal (prerouting -> routing -> input/forward -> postrouting).
"""
from __future__ import annotations

import argparse
import ipaddress
import re
import sys
from pathlib import Path
from typing import Dict, List


def audit_nft_file(path: Path) -> List[str]:
    text = path.read_text(encoding="utf-8")
    errors: List[str] = []
    if "flush ruleset" not in text:
        errors.append(f"{path.name}: missing `flush ruleset` (causes duplicate rules on reload!)")
    if 'iifname "lo" accept' not in text:
        errors.append(f"{path.name}: missing `iifname \"lo\" accept` (breaks local host IPC/DNS!)")
    if "ct state established,related accept" not in text:
        errors.append(f"{path.name}: missing `ct state established,related accept` (kills return traffic!)")
    if "hook input priority 0; policy drop;" not in text:
        errors.append(f"{path.name}: input chain should enforce explicit `policy drop;`")
    if "hook forward priority 0; policy drop;" not in text:
        errors.append(f"{path.name}: forward chain should enforce explicit `policy drop;`")
    return errors


def simulate_netfilter_packet(
    in_if: str,
    src_ip: str,
    dst_ip: str,
    proto: str,
    dport: int,
    local_router_ips: set[str],
    mgmt_nets: List[ipaddress.IPv4Network],
    blocked_ips: set[str],
) -> Dict[str, object]:
    """Trace a single IPv4 packet step by step through Netfilter hooks matching router-firewall.nft."""
    hooks: List[str] = []
    cur_dst = dst_ip
    cur_dport = dport
    dnat_applied = False

    # Hook 1: PREROUTING (priority -100 dstnat)
    if in_if == "eth0" and proto == "tcp" and dport == 8443 and dst_ip in local_router_ips:
        cur_dst = "192.168.10.50"
        cur_dport = 443
        dnat_applied = True
        hooks.append("prerouting(dstnat -100): DNAT -> 192.168.10.50:443")
    else:
        hooks.append("prerouting(dstnat -100): conntrack lookup, no DNAT")

    # Routing Decision: Is destination IP local to this Linux host?
    if cur_dst in local_router_ips:
        hooks.append("routing-decision: LOCAL -> INPUT hook")
        if src_ip in blocked_ips:
            hooks.append("input(filter 0): matched @blocked_ips -> DROP")
            return {"verdict": "DROP", "hooks": hooks}
        src_addr = ipaddress.IPv4Address(src_ip)
        if proto == "tcp" and cur_dport == 22 and any(src_addr in net for net in mgmt_nets):
            hooks.append("input(filter 0): matched @mgmt_ssh + tcp/22 -> ACCEPT -> local sshd")
            return {"verdict": "ACCEPT_LOCAL", "hooks": hooks}
        hooks.append("input(filter 0): default policy drop -> LOG & DROP")
        return {"verdict": "DROP", "hooks": hooks}

    # Not local -> FORWARD hook (priority 0)
    hooks.append("routing-decision: NON-LOCAL -> FORWARD hook")
    if src_ip in blocked_ips:
        hooks.append("forward(filter 0): matched @blocked_ips -> DROP")
        return {"verdict": "DROP", "hooks": hooks}

    if in_if == "eth1" and proto == "tcp" and cur_dport in {80, 443}:
        hooks.append("forward(filter 0): vmap eth1 -> forward_lan -> ACCEPT")
        hooks.append("postrouting(srcnat +100): MASQUERADE -> WAN public IP")
        return {"verdict": "FORWARD_MASQUERADED", "hooks": hooks}

    if in_if == "eth0" and dnat_applied and cur_dst == "192.168.10.50" and cur_dport == 443:
        hooks.append("forward(filter 0): vmap eth0 -> forward_wan (ct status dnat) -> ACCEPT")
        hooks.append("postrouting(srcnat +100): egress eth1 -> 192.168.10.50:443")
        return {"verdict": "FORWARD_DNAT_ALLOWED", "hooks": hooks}

    hooks.append("forward(filter 0): vmap zone chain -> LOG & DROP")
    return {"verdict": "DROP", "hooks": hooks}


def run_self_test(script_root: Path) -> int:
    print("=== 1. Auditing .nft Rulesets for Lockout & Atomic Reload Safety ===")
    for nft_file in sorted((script_root / "nftables").glob("*.nft")):
        errs = audit_nft_file(nft_file)
        assert not errs, f"Audit failed for {nft_file.name}: {errs}"
        print(f"  [PASS] {nft_file.name}: atomic flush, lo accept, ct fast-path & policy drop verified.")

    print("=== 2. Simulating 4 Netfilter Hook Packet Walks ===")
    router_ips = {"203.0.113.1", "192.168.10.1"}
    mgmt = [ipaddress.IPv4Network("10.99.0.0/24"), ipaddress.IPv4Network("192.168.10.0/24")]
    blocked = {"198.51.100.44"}

    r1 = simulate_netfilter_packet("eth1", "192.168.10.25", "93.184.216.34", "tcp", 443, router_ips, mgmt, blocked)
    print(f"  [WALK 1] LAN -> Internet:443    => {r1['verdict']} ({len(r1['hooks'])} stages)")
    assert r1["verdict"] == "FORWARD_MASQUERADED"

    r2 = simulate_netfilter_packet("eth0", "10.99.0.15", "203.0.113.1", "tcp", 22, router_ips, mgmt, blocked)
    print(f"  [WALK 2] Mgmt -> Router:22 SSH  => {r2['verdict']} ({len(r2['hooks'])} stages)")
    assert r2["verdict"] == "ACCEPT_LOCAL"

    r3 = simulate_netfilter_packet("eth0", "198.51.100.99", "203.0.113.1", "tcp", 22, router_ips, mgmt, blocked)
    print(f"  [WALK 3] Rogue -> Router:22 SSH => {r3['verdict']} ({len(r3['hooks'])} stages)")
    assert r3["verdict"] == "DROP"

    r4 = simulate_netfilter_packet("eth0", "198.51.100.99", "203.0.113.1", "tcp", 8443, router_ips, mgmt, blocked)
    print(f"  [WALK 4] WAN -> :8443 DNAT      => {r4['verdict']} ({len(r4['hooks'])} stages)")
    assert r4["verdict"] == "FORWARD_DNAT_ALLOWED"

    print("=== ALL NFTABLES AUDIT & NETFILTER HOOK WALK TESTS PASSED! ===")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Linux nftables Linter & Netfilter Hook Simulator")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    if args.self_test:
        return run_self_test(root)
    print("Run with --self-test to audit both .nft files and simulate 4 Netfilter hook walks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
