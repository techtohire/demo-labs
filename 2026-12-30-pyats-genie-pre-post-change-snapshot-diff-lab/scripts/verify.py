#!/usr/bin/env python3
"""Automated verification for Build #13: Cisco pyATS / Genie Pre/Post-Change Operational Snapshot Diff."""
import json
import sys
from pathlib import Path

EV_PATH = Path(__file__).resolve().parent.parent / "captures" / "pyats-diff-evidence.json"


def check(name: str, ok: bool, detail: str):
    print(f"[{'PASS' if ok else 'FAIL'}] {name} — {detail}")
    return ok


def main():
    if not EV_PATH.exists():
        print(f"[FAIL] Missing evidence file: {EV_PATH}")
        sys.exit(1)
    ev = json.loads(EV_PATH.read_text(encoding="utf-8"))
    results = [
        check(
            "Golden pre-change snapshot captured 2 OSPF Full neighbors & 2-way ECMP on Dist-1",
            ev.get("pre_ecmp_ok") and ev.get("pre_snapshot_ok"),
            f"ecmp={ev.get('pre_ecmp_ok')} snap={ev.get('pre_snapshot_ok')}",
        ),
        check(
            "After 1-line passive-interface on Core-2, Host-A -> Host-B ping STILL passed (0% loss) masking outage",
            ev.get("post_ping_still_ok"),
            f"ping_masked={ev.get('post_ping_still_ok')}",
        ),
        check(
            "change_gate.py (genie diff) FAILED (rc=1) catching dropped OSPF neighbor & missing ECMP next-hop",
            ev.get("gate_failed_rc") == 1 and bool(ev.get("diff_ospf")) and bool(ev.get("diff_routing")),
            f"gate_rc={ev.get('gate_failed_rc')} ospf_diff={bool(ev.get('diff_ospf'))} route_diff={bool(ev.get('diff_routing'))}",
        ),
        check(
            "1-line rollback restored 2-way ECMP & genie diff pre/ vs rollback/ returned PASS (rc=0, 0 diffs)",
            ev.get("rollback_gate_rc") == 0 and ev.get("rollback_ecmp_ok"),
            f"rollback_rc={ev.get('rollback_gate_rc')} ecmp_restored={ev.get('rollback_ecmp_ok')}",
        ),
    ]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
