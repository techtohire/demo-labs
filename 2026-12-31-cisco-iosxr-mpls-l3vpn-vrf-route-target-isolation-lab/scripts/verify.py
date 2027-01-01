#!/usr/bin/env python3
"""Automated 5-check verification for Cisco IOS XRd 26.1.1 MPLS L3VPN Multi-Tenant Isolation Lab."""
import json
import sys
from pathlib import Path

EV = Path(__file__).resolve().parent.parent / "captures" / "mpls-l3vpn-evidence.json"


def main():
    if not EV.exists():
        print(f"[FAIL] Missing evidence file: {EV}")
        sys.exit(1)
    d = json.loads(EV.read_text(encoding="utf-8"))
    checks = [
        (
            "P-Core is 100% BGP-free (zero 10.99.x.x customer routes in P-Core IPv4 RIB)",
            bool(d.get("pcore_bgp_free")),
            f"pcore_bgp_free={d.get('pcore_bgp_free')}",
        ),
        (
            "Overlapping-IP multi-tenancy: identical 10.99.1.10->10.99.2.10 returns distinct RED & BLUE HTTP banners",
            "TENANT_RED_SITE_B" in d.get("red_http_baseline", "") and "TENANT_BLUE_SITE_B" in d.get("blue_http_baseline", ""),
            f"red={d.get('red_http_baseline','').strip()!r} blue={d.get('blue_http_baseline','').strip()!r}",
        ),
        (
            "Wire-captured 2-label MPLS packets transiting P-Core + active LDP/VPNv4 labels",
            bool(d.get("mpls_two_label_captured")) and "24" in d.get("pe1_vpnv4_labels", ""),
            f"two_label_cap={d.get('mpls_two_label_captured')}",
        ),
        (
            "Route-Target fault (65000:100 -> 65000:999 on PE-2) breaks Tenant RED ONLY while Tenant BLUE stays 100% unaffected",
            bool(d.get("rt_fault_red_failed")) and "TENANT_BLUE_SITE_B" in d.get("rt_fault_blue_ok", ""),
            f"red_failed={d.get('rt_fault_red_failed')} blue_ok={d.get('rt_fault_blue_ok','').strip()!r}",
        ),
        (
            "Cisco IOS-XR atomic 'rollback configuration last 1' restored Tenant RED HTTP banner cleanly",
            bool(d.get("rollback_ok")) and "TENANT_RED_SITE_B" in d.get("red_http_restored", ""),
            f"rollback_ok={d.get('rollback_ok')} red_restored={d.get('red_http_restored','').strip()!r}",
        ),
    ]
    failed = 0
    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name} — {detail}")
        if not ok:
            failed += 1
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
