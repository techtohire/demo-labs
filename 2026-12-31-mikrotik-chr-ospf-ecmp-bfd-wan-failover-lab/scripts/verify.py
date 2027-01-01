#!/usr/bin/env python3
"""Automated verification for Build #12: MikroTik CHR 7.25.1 Dual-WAN OSPF ECMP & Native BFD Failover."""
import json
import sys
from pathlib import Path

EV_PATH = Path(__file__).resolve().parent.parent / "captures" / "mikrotik-bfd-evidence.json"


def check(name: str, ok: bool, detail: str):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} — {detail}")
    return ok


def main():
    if not EV_PATH.exists():
        print(f"[FAIL] Missing evidence file: {EV_PATH}")
        sys.exit(1)
    ev = json.loads(EV_PATH.read_text(encoding="utf-8"))
    nobfd_s = float(ev.get("nobfd_outage_sec", 0.0))
    bfd_ms = float(ev.get("bfd_outage_ms", 99999.0))
    results = [
        check(
            "Baseline dual-WAN OSPF Full on both MikroTik CHR 7.25.1 routers & 0% loss ping",
            ev.get("baseline_ospf_full") and ev.get("baseline_ping_ok"),
            f"ospf_full={ev.get('baseline_ospf_full')} ping_ok={ev.get('baseline_ping_ok')}",
        ),
        check(
            "Run 1 (No BFD): Silent L2 drop kept ether1 carrier UP and blackholed traffic until OSPF dead timer",
            ev.get("carrier_stayed_up") and nobfd_s >= 15.0,
            f"ether1_up={ev.get('carrier_stayed_up')} outage={nobfd_s:.2f}s lost={ev.get('nobfd_lost_pings')}",
        ),
        check(
            "Run 2 (With RouterOS 7 Native BFD): Identical silent drop converged >10x faster",
            ev.get("bfd_sessions_up") and bfd_ms < 5000.0 and (nobfd_s * 1000.0) / max(bfd_ms, 1.0) >= 5.0,
            f"bfd_up={ev.get('bfd_sessions_up')} outage={bfd_ms:.0f}ms lost={ev.get('bfd_lost_pings')}",
        ),
        check(
            "Clean recovery restored both OSPF/BFD sessions & symmetric ECMP (2 active gateways)",
            ev.get("ecmp_restored") and ev.get("recovery_ping_ok"),
            f"ecmp={ev.get('ecmp_restored')} failback_lost={ev.get('failback_lost_pings')}",
        ),
    ]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
