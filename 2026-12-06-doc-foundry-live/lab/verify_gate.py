#!/usr/bin/env python3
"""Verify brittle-vs-hardened Sigma rules on synthetic events and test the approval gate."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-dir", type=Path, required=True)
    ap.add_argument("--bundle-dir", type=Path, required=True)
    ap.add_argument("--brittle-rule", type=Path, required=True)
    ap.add_argument("--events", type=Path, required=True)
    ap.add_argument("--approver", default="soc-lead")
    args = ap.parse_args()

    sys.path.insert(0, str(args.app_dir))
    from src import governance, mcp_server
    from src.engine import evaluate
    from src.state import GateDecision

    brittle = yaml.safe_load(args.brittle_rule.read_text(encoding="utf-8"))
    hardened_path = args.bundle_dir / "rule.yml"
    hardened = yaml.safe_load(hardened_path.read_text(encoding="utf-8"))
    events = json.loads(args.events.read_text(encoding="utf-8"))

    print("=== 1. BRITTLE vs HARDENED RULE ON SYNTHETIC EVENTS ===")
    b_pos = [evaluate(brittle["detection"], e) for e in events["positives"]]
    b_neg = [evaluate(brittle["detection"], e) for e in events["negatives"]]
    b_adv = [evaluate(brittle["detection"], e) for e in events["adversarial_renamed"]]
    h_pos = [evaluate(hardened["detection"], e) for e in events["positives"]]
    h_neg = [evaluate(hardened["detection"], e) for e in events["negatives"]]
    h_adv = [evaluate(hardened["detection"], e) for e in events["adversarial_renamed"]]

    print(f"Brittle  ({brittle.get('id', 'v1')}): positives={sum(b_pos)}/{len(b_pos)} negatives_fp={sum(b_neg)}/{len(b_neg)} renamed_caught={sum(b_adv)}/{len(b_adv)}")
    print(f"Hardened ({hardened.get('title', 'v2')}): positives={sum(h_pos)}/{len(h_pos)} negatives_fp={sum(h_neg)}/{len(h_neg)} renamed_caught={sum(h_adv)}/{len(h_adv)}")

    assert all(b_pos) and not any(b_neg), "Brittle rule should match baseline positives with 0 FP"
    assert not all(b_adv), "Brittle rule should miss renamed-binary mutations"
    assert all(h_pos) and not any(h_neg), "Hardened rule must match all positives with 0 FP"
    assert all(h_adv), "Hardened rule must catch all renamed-binary mutations"

    print("\n=== 2. KARTIKEYA DEPLOYMENT APPROVAL GATE ===")
    proof = json.loads((args.bundle_dir / "proof.json").read_text(encoding="utf-8"))
    gate = GateDecision(**proof["gate"])
    content_hash = proof["content_hash"]
    print(f"Bundle hash   : {content_hash}")
    print(f"Gate decision : tier={gate.tier} score={gate.score} requires_human={gate.requires_human}")

    # 2a. Unapproved deploy must be refused
    try:
        mcp_server.deploy_detection(str(args.bundle_dir), token=None, approver="agent")
        raise AssertionError("Unapproved deploy unexpectedly succeeded")
    except mcp_server.EgressDenied as exc:
        print(f"[PASS] Unapproved deploy REFUSED: {exc}")

    # 2b. Approval bound to a different hash must be refused
    wrong_hash = "sha256:" + ("0" * 64)
    wrong_token = governance.issue_approval(gate, wrong_hash, args.approver)
    try:
        mcp_server.deploy_detection(str(args.bundle_dir), token=wrong_token, approver=args.approver)
        raise AssertionError("Mismatched-hash approval unexpectedly succeeded")
    except mcp_server.EgressDenied as exc:
        print(f"[PASS] Mismatched-hash approval REFUSED: {exc}")

    # 2c. Approval bound to the exact bundle hash must succeed
    valid_token = governance.issue_approval(gate, content_hash, args.approver)
    record = mcp_server.deploy_detection(str(args.bundle_dir), token=valid_token, approver=args.approver)
    assert record["content_hash"] == content_hash
    assert record["approver"] == args.approver
    print(f"[PASS] Bound human approval ACCEPTED (token={valid_token[:16]}...):")
    print(json.dumps({
        "deployed_rule": Path(record["deployed_rule"]).name,
        "content_hash": record["content_hash"],
        "approver": record["approver"],
        "gate_tier": record["gate_tier"],
        "note": record["note"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
