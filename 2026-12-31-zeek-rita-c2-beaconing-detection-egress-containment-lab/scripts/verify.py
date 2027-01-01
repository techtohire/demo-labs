#!/usr/bin/env python3
"""Automated 5-check verifier for Build #15 (Zeek 8.0.12 + RITA v5.1.2 + MikroTik CHR)."""
import json, sys
from pathlib import Path

CAP = Path(__file__).resolve().parent.parent / "captures"
m = json.loads((CAP / "live_metrics.json").read_text())

checks = [
    ("Zeek 8.0.12 passive SPAN captured >= 80 TLS flows (conn.log + ssl.log)",
     m["conn_count"] >= 80 and m["ssl_count"] >= 80,
     f"conn.log={m['conn_count']} flows, ssl.log={m['ssl_count']} handshakes"),
    ("RITA v5.1.2 separates C2 beacon from irregular Normal-User browsing",
     float(m["c2_score"]) > float(m["normal_score"]) + 0.15,
     f"C2={m['c2_score']} vs Normal-User={m['normal_score']} (Poller={m['poller_score']})"),
    ("Poller baselining via never_included_subnets removes Legit-Poller while keeping C2 #1 High",
     m["poller_filtered_out"] and m["c2_still_high_after_baseline"],
     f"rows before={len(m['rita_before'])}, after={len(m['rita_after'])}"),
    ("MikroTik CHR 7.25.1 surgical drop blocks C2 with counter delta & 0 collateral damage",
     m["drop_delta"] > 0 and m["c2_blocked_rc"] != 0 and m["normal_during_block"] == "200" and m["poller_during_block"] == "200",
     f"drop_delta=+{m['drop_delta']} pkts, C2 rc={m['c2_blocked_rc']}, Normal={m['normal_during_block']}, Poller={m['poller_during_block']}"),
    ("Deliberate rollback & restore verified (disable -> 200 OK -> re-enable -> blocked)",
     m["rollback_c2_http"] == "200" and m["restored_c2_rc"] != 0 and m["restored_drop_delta"] > 0,
     f"rollback={m['rollback_c2_http']}, restored_rc={m['restored_c2_rc']}, restored_delta=+{m['restored_drop_delta']} pkts"),
]

all_ok = True
for i, (name, ok, detail) in enumerate(checks, 1):
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] Check {i}: {name} -- {detail}")
    if not ok:
        all_ok = False
print(f"RESULT: {'5/5 PASS' if all_ok else 'FAILED'}")
sys.exit(0 if all_ok else 1)
