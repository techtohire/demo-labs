#!/usr/bin/env python3
"""Automated verification for Build #10: Nokia SR Linux & Arista cEOS Atomic gNMI Config Push Lab."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EV = ROOT / "captures" / "srl-gnmi-evidence.json"


def main():
    if not EV.exists():
        print(f"FAIL: missing {EV}")
        return 1
    ev = json.loads(EV.read_text(encoding="utf-8"))
    checks = [
        (
            "Baseline: Nokia SR Linux <-> Arista cEOS eBGP Established & 10.75.100.1 unreachable",
            ev.get("baseline_ebgp_up") is True and ev.get("baseline_ping_blocked") is True,
            f"ebgp={ev.get('baseline_ebgp_up')} baseline_blocked={ev.get('baseline_ping_blocked')}",
        ),
        (
            "Atomic gNMI Set pushed lo0.0 (10.75.100.1/32), Arista learned /32 & host-b ping 0% loss",
            ev.get("post_set_arista_learned") is True and ev.get("post_set_ping_ok") is True,
            f"rtt={ev.get('post_set_rtt_ms')} ms",
        ),
        (
            "Invalid YANG path rejected atomically by SR Linux schema validator",
            ev.get("schema_rejected") is True,
            ev.get("schema_reject_error", "")[:120],
        ),
        (
            "Compressed on-change gNMI Subscribe captured live state change event",
            ev.get("onchange_captured") is True,
            ev.get("onchange_status", ""),
        ),
        (
            "Atomic gNMI Delete withdrew 10.75.100.1/32 from Arista RIB & restore re-established ping",
            ev.get("delete_withdrawn") is True and ev.get("restore_ping_ok") is True,
            f"withdrawn={ev.get('delete_withdrawn')} restored={ev.get('restore_ping_ok')}",
        ),
    ]
    ok_all = True
    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name} — {detail}")
        ok_all = ok_all and ok
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
