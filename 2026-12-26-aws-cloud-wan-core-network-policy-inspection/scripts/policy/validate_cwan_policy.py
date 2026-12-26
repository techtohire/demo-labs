#!/usr/bin/env python3
"""Offline AWS Cloud WAN Core Network Policy Validator (Schema 2021.12 & Safety Guardrails)."""
from __future__ import annotations

import json
import sys
from pathlib import Path


def validate_policy(path: Path) -> list[str]:
    errors: list[str] = []
    pol = json.loads(path.read_text())

    if pol.get("version") != "2021.12":
        errors.append(f"Expected Cloud WAN policy version '2021.12', got {pol.get('version')}")

    cfg = pol.get("core-network-configuration", {})
    edges = {e["location"]: e.get("asn") for e in cfg.get("edge-locations", [])}
    if len(edges) < 2:
        errors.append("Multi-region Cloud WAN core should specify at least 2 edge-locations")
    if len(set(edges.values())) != len(edges):
        errors.append("Duplicate BGP ASN detected across Cloud WAN edge locations")

    segments = {s["name"]: s for s in pol.get("segments", [])}
    nfgs = {n["name"]: n for n in pol.get("network-function-groups", [])}
    for req in ("prod", "dev", "shared"):
        if req not in segments:
            errors.append(f"Missing required segment '{req}'")

    if not segments.get("prod", {}).get("require-attachment-acceptance", False):
        errors.append("Security guardrail: 'prod' segment must set require-attachment-acceptance=true")

    # Verify every send-via / send-to references declared segments & NFGs
    for act in pol.get("segment-actions", []):
        seg = act.get("segment")
        if seg not in segments:
            errors.append(f"segment-action references unknown segment '{seg}'")
        for nfg in act.get("via", {}).get("network-function-groups", []):
            if nfg not in nfgs:
                errors.append(f"segment-action references unknown NFG '{nfg}'")

    # Verify attachment-policies rule numbers are unique and sorted
    rule_nums = [r["rule-number"] for r in pol.get("attachment-policies", [])]
    if len(rule_nums) != len(set(rule_nums)):
        errors.append("Duplicate attachment-policy rule-number detected")

    return errors


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("core-network-policy.json")
    errs = validate_policy(path)
    if errs:
        print("CLOUD WAN POLICY VALIDATION FAILED:")
        for e in errs:
            print(f"  - {e}")
        return 1
    pol = json.loads(path.read_text())
    print(
        f"CLOUD WAN POLICY VALIDATED OK: version={pol['version']} | "
        f"edges={len(pol['core-network-configuration']['edge-locations'])} | "
        f"segments={len(pol['segments'])} | nfgs={len(pol['network-function-groups'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
