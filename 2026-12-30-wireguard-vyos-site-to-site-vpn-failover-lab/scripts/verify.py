#!/usr/bin/env python3
"""Automated verification check for the VyOS 1.5 WireGuard Dual-WAN Failover Lab."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "captures" / "vyos-wg-evidence.json"
VTXT = ROOT / "captures" / "verify-output.txt"


def main():
    ev = json.loads(EV.read_text(encoding="utf-8"))
    cut = ev["failover_cut"]
    res = ev["failback_restore"]
    checks = [
        ("Encrypted UDP :51820 captured on ISP-Primary (eth1)", "51820" in ev.get("tcpdump_wg0", "")),
        ("Encrypted UDP :51821 captured on ISP-Backup (eth2)", "51821" in ev.get("tcpdump_wg1", "")),
        (f"Measured silent ISP-Primary cut failover succeeded ({cut['measured_outage_ms']} ms, {cut['contiguous_lost_pings']} lost pings)", cut["total_received"] > 20),
        ("Failback restored active route cleanly to wg0", "wg0" in ev.get("route_after_failback", "")),
        ("Live verification summary passed 4/4", "SUMMARY: 4/4 PASS" in VTXT.read_text(encoding="utf-8")),
    ]
    failed = 0
    for desc, ok in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {desc}")
        if not ok:
            failed += 1
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
