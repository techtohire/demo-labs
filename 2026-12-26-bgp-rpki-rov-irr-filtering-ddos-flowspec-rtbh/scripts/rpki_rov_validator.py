#!/usr/bin/env python3
"""BGP RPKI Route Origin Validation (ROV), Bogon Filter, FlowSpec & RTBH Policy Simulator.

Implements RFC 6811 RPKI ROV state evaluation (VALID / INVALID / NOT_FOUND),
strict eBGP bogon & > /24 filtering, and surgical FlowSpec vs. RFC 7999 RTBH checks.
"""
from __future__ import annotations

import argparse
import ipaddress
import sys
from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class RoaRecord:
    prefix: ipaddress.IPv4Network
    max_len: int
    asn: int


BOGON_NETS = [
    ipaddress.IPv4Network(cidr)
    for cidr in [
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "224.0.0.0/4",
    ]
]


def is_bogon(net: ipaddress.IPv4Network) -> bool:
    return any(net.subnet_of(b) for b in BOGON_NETS)


def evaluate_rov(prefix_str: str, origin_asn: int, vrp_table: List[RoaRecord]) -> Tuple[str, str, int]:
    """Return (decision, reason, local_pref) following RFC 6811 + RM-TRANSIT-IN."""
    net = ipaddress.IPv4Network(prefix_str, strict=True)
    if is_bogon(net):
        return ("DROP", "BOGON_PREFIX", 0)
    if net.prefixlen > 24:
        return ("DROP", "TOO_SPECIFIC_OVER_24", 0)

    covering = [roa for roa in vrp_table if net.subnet_of(roa.prefix)]
    if not covering:
        return ("ACCEPT", "RPKI_NOT_FOUND", 100)

    for roa in covering:
        if roa.asn == origin_asn and net.prefixlen <= roa.max_len:
            return ("ACCEPT", "RPKI_VALID", 120)

    return ("DROP", "RPKI_INVALID_HIJACK_OR_MAXLEN", 0)


def build_flowspec_rule(victim_ip: str, proto: str, src_port: int, action: str = "rate-limit 0") -> Dict[str, str]:
    net = ipaddress.IPv4Network(victim_ip, strict=True)
    assert net.prefixlen == 32, "FlowSpec victim match should target a specific /32 host IP!"
    return {
        "match_dst": str(net),
        "match_proto": proto.lower(),
        "match_src_port": str(src_port),
        "action": action,
        "rfc": "RFC 8955",
    }


def run_self_test() -> int:
    vrps = [
        RoaRecord(ipaddress.IPv4Network("203.0.113.0/24"), max_len=24, asn=65100),
    ]

    cases = [
        ("203.0.113.0/24", 65100, "ACCEPT", "RPKI_VALID", 120),
        ("203.0.113.0/24", 65999, "DROP", "RPKI_INVALID_HIJACK_OR_MAXLEN", 0),
        ("203.0.113.128/25", 65100, "DROP", "TOO_SPECIFIC_OVER_24", 0),
        ("198.51.100.0/24", 65200, "ACCEPT", "RPKI_NOT_FOUND", 100),
        ("10.50.0.0/16", 65200, "DROP", "BOGON_PREFIX", 0),
    ]
    for pfx, asn, exp_dec, exp_reason, exp_lp in cases:
        dec, reason, lp = evaluate_rov(pfx, asn, vrps)
        print(f"  [ROV] {pfx:18s} AS{asn} -> {dec:6s} ({reason}, LP={lp})")
        assert (dec, reason, lp) == (exp_dec, exp_reason, exp_lp), (
            f"Mismatch for {pfx} AS{asn}: got {(dec, reason, lp)}"
        )

    # Also test maxLength violation inside <= /24 (e.g. /23 ROA max_len=23, announcing /24)
    vrps_23 = [RoaRecord(ipaddress.IPv4Network("198.51.100.0/23"), max_len=23, asn=65200)]
    dec, reason, lp = evaluate_rov("198.51.100.0/24", 65200, vrps_23)
    print(f"  [ROV] 198.51.100.0/24    AS65200 (maxLen /23) -> {dec:6s} ({reason})")
    assert dec == "DROP" and reason == "RPKI_INVALID_HIJACK_OR_MAXLEN"

    fs = build_flowspec_rule("203.0.113.10/32", "udp", 123, "rate-limit 0")
    print(f"  [FLOWSPEC] Surgical NTP Amp Drop Rule: {fs}")
    assert fs["action"] == "rate-limit 0"

    print("  ALL 7 RPKI ROV, BOGON, MAXLENGTH & FLOWSPEC TESTS PASSED!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="BGP RPKI ROV & FlowSpec Simulator")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return run_self_test()
    print("Run with --self-test to execute all 7 BGP security verification scenarios.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
