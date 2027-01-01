#!/usr/bin/env python3
"""Automated 5-check verifier for Build #17 (Read-Only MCP Network Diagnostics Agent)."""
import json, sys
from pathlib import Path

CAP = Path(__file__).resolve().parent.parent / "captures"
m = json.loads((CAP / "live_metrics.json").read_text())

checks = [
    ("Healthy baseline: Cisco IOSv + Arista cEOS OSPF FULL & Host-A -> Host-B 0% loss",
     m["baseline_ospf_full"] and m["baseline_ping_ok"],
     f"baseline_full={m['baseline_ospf_full']}, ping_ok={m['baseline_ping_ok']}"),
    ("Injected OSPF Area ID mismatch (area 10 vs area 0) drops adjacency & breaks end-to-end ping",
     m["fault_ospf_down"] and m["fault_ping_failed"],
     f"fault_ospf_down={m['fault_ospf_down']}, ping_failed={m['fault_ping_failed']}"),
    ("Live MCP read-only agent (Colab GPU Ollama) calls whitelisted tools & pinpoints Area 10 vs Area 0",
     len(m["diag_tool_calls"]) >= 2 and m["diag_identified_area_mismatch"],
     f"tool_calls={len(m['diag_tool_calls'])}, identified_area_mismatch={m['diag_identified_area_mismatch']}"),
    ("Write attempt hard-blocked (-32003 POLICY_DENIED), logged to mcp-audit.jsonl & config SHA-256 untouched",
     m["write_denied"] and m["cfg_hash_before"] == m["cfg_hash_after"] and m["audit_has_denial"],
     f"write_denied={m['write_denied']}, hash_match={m['cfg_hash_before'][:10]}=={m['cfg_hash_after'][:10]}"),
    ("Human-approved 1-line area 0 fix restores OSPF FULL & Host-A -> Host-B 0% loss",
     m["restored_ospf_full"] and m["restored_ping_ok"],
     f"restored_full={m['restored_ospf_full']}, ping_ok={m['restored_ping_ok']}"),
]

all_ok = True
for i, (name, ok, detail) in enumerate(checks, 1):
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] Check {i}: {name} -- {detail}")
    if not ok:
        all_ok = False
print(f"RESULT: {'5/5 PASS' if all_ok else 'FAILED'}")
sys.exit(0 if all_ok else 1)
