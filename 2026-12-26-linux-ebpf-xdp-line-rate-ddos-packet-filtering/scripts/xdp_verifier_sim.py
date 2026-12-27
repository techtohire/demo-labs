#!/usr/bin/env python3
"""Offline Linux eBPF XDP C Source Auditor & Line-Rate Packet Pipeline Simulator.

Verifies mandatory eBPF verifier bounds checks (`data_end`), lock-free per-CPU
BPF map usage (`BPF_MAP_TYPE_PERCPU_ARRAY`), and simulates XDP_DROP / XDP_PASS
verdicts before Linux `sk_buff` allocation.
"""
import argparse
import sys
from pathlib import Path


def audit_xdp_c(path: Path) -> list[str]:
    src = path.read_text()
    errors: list[str] = []
    if 'SEC("xdp")' not in src:
        errors.append("xdp_c: missing SEC(\"xdp\") program entry point")
    if "data_end" not in src or "(void *)(eth + 1) > data_end" not in src or "(void *)(ip + 1) > data_end" not in src:
        errors.append("xdp_c: missing mandatory eBPF verifier packet bounds checks against data_end")
    if "BPF_MAP_TYPE_PERCPU_ARRAY" not in src:
        errors.append("xdp_c: should use lock-free BPF_MAP_TYPE_PERCPU_ARRAY for line-rate counters")
    if "BPF_MAP_TYPE_HASH" not in src:
        errors.append("xdp_c: missing O(1) BPF_MAP_TYPE_HASH blocklist map")
    if "XDP_DROP" not in src or "XDP_PASS" not in src:
        errors.append("xdp_c: must return both XDP_DROP and XDP_PASS")
    if 'SEC("license")' not in src:
        errors.append("xdp_c: missing GPL license section required for BPF helpers")
    return errors


def simulate_xdp(pkt: dict, blocklist: set[str]) -> dict:
    """Simulate our XDP driver-hook evaluation prior to Linux sk_buff allocation."""
    if pkt.get("eth_proto") != "IPv4":
        return {"action": "XDP_PASS", "reason": "non-IPv4 (ARP/IPv6/LLDP)", "sk_buff_allocated": True}
    if pkt.get("ihl_bytes", 20) < 20:
        return {"action": "XDP_DROP", "reason": "malformed IPv4 header", "sk_buff_allocated": False}
    if pkt["src_ip"] in blocklist:
        return {"action": "XDP_DROP", "reason": "blocked_ipv4_map O(1) hit", "sk_buff_allocated": False}
    if pkt.get("proto") == "UDP" and pkt.get("sport") == 123:
        return {"action": "XDP_DROP", "reason": "UDP/123 NTP amplification flood", "sk_buff_allocated": False}
    return {"action": "XDP_PASS", "reason": "clean traffic -> normal kernel stack", "sk_buff_allocated": True}


def run_self_test() -> int:
    root = Path(__file__).resolve().parent
    errs = audit_xdp_c(root / "xdp" / "xdp_ddos_drop.c")
    assert not errs, f"XDP C audit failed: {errs}"
    print("[PASS] Case 1: xdp_ddos_drop.c audited (verifier bounds checks + PERCPU_ARRAY + HASH map + GPL)")

    blocklist = {"198.51.100.77", "203.0.113.99"}

    # Case 2: Blocklisted botnet IPv4 flood -> XDP_DROP with ZERO sk_buff allocation!
    v2 = simulate_xdp({"eth_proto": "IPv4", "src_ip": "198.51.100.77", "proto": "TCP", "dport": 443}, blocklist)
    assert v2["action"] == "XDP_DROP" and not v2["sk_buff_allocated"], f"Expected XDP_DROP: {v2}"
    print("[PASS] Case 2: Botnet 198.51.100.77 flood -> XDP_DROP in NIC driver (0 sk_buff allocated!)")

    # Case 3: Volumetric UDP/123 NTP amplification -> XDP_DROP at line rate!
    v3 = simulate_xdp({"eth_proto": "IPv4", "src_ip": "192.0.2.50", "proto": "UDP", "sport": 123, "dport": 54321}, blocklist)
    assert v3["action"] == "XDP_DROP" and not v3["sk_buff_allocated"], f"Expected XDP_DROP on NTP amp: {v3}"
    print("[PASS] Case 3: UDP/123 NTP amplification packet -> XDP_DROP at line rate (0 sk_buff!)")

    # Case 4: Legitimate HTTPS customer -> XDP_PASS straight to Linux stack & nftables!
    v4 = simulate_xdp({"eth_proto": "IPv4", "src_ip": "192.0.2.10", "proto": "TCP", "sport": 51000, "dport": 443}, blocklist)
    assert v4["action"] == "XDP_PASS" and v4["sk_buff_allocated"], f"Expected XDP_PASS: {v4}"
    print("[PASS] Case 4: Legit HTTPS client 192.0.2.10 -> XDP_PASS cleanly into Linux stack")

    # Case 5: ARP neighbor discovery -> XDP_PASS immediately so L2 never breaks!
    v5 = simulate_xdp({"eth_proto": "ARP", "src_ip": "0.0.0.0"}, blocklist)
    assert v5["action"] == "XDP_PASS", f"ARP must pass: {v5}"
    print("[PASS] Case 5: ARP frame -> XDP_PASS (Layer 2 adjacency preserved!)")

    print("ALL 5 LINUX EBPF XDP AUDIT & LINE-RATE PIPELINE SELF-TESTS PASSED!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Linux eBPF XDP Auditor & Simulator")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return run_self_test()
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
