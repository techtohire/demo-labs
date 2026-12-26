#!/usr/bin/env python3
"""Pre-merge Firewall-as-Code Policy Guardrail (blocks risky 0.0.0.0/0 admin rules & duplicate priorities)."""
from __future__ import annotations

import ipaddress
import sys
from pathlib import Path

import yaml

FORBIDDEN_PUBLIC_PORTS = {"22", "23", "3389", "445", "5432", "3306"}


def validate_catalog(path: Path) -> list[str]:
    errors: list[str] = []
    data = yaml.safe_load(path.read_text())
    rules = data.get("rules", [])
    if not rules:
        return ["No firewall rules found in catalog."]

    seen_names: set[str] = set()
    seen_priorities: set[int] = set()

    for idx, rule in enumerate(rules, start=1):
        name = rule.get("name", f"rule-{idx}")
        prio = rule.get("priority")
        action = str(rule.get("action", "")).lower()
        ports = {str(p) for p in rule.get("ports", [])}
        sources = rule.get("source_cidrs", [])
        dests = rule.get("destination_cidrs", [])

        if name in seen_names:
            errors.append(f"Duplicate rule name: {name}")
        seen_names.add(name)

        if prio in seen_priorities:
            errors.append(f"Duplicate rule priority {prio} on {name}")
        seen_priorities.add(prio)

        if not rule.get("logging", False):
            errors.append(f"Rule {name} must enable logging: true for SIEM auditability")

        for cidr in sources + dests:
            try:
                net = ipaddress.ip_network(cidr, strict=False)
            except ValueError as exc:
                errors.append(f"Rule {name} has invalid CIDR {cidr}: {exc}")
                continue
            if action == "allow" and cidr in sources and str(net) == "0.0.0.0/0":
                risky = ports.intersection(FORBIDDEN_PUBLIC_PORTS)
                if risky:
                    errors.append(f"POLICY VIOLATION: Rule {name} exposes ports {sorted(risky)} to 0.0.0.0/0")
    return errors


def main() -> int:
    catalog = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("firewall-intent.yaml")
    errors = validate_catalog(catalog)
    if errors:
        print("FIREWALL INTENT POLICY GATE FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    data = yaml.safe_load(catalog.read_text())
    print(f"POLICY GATE PASSED: {len(data['rules'])} rules validated cleanly in {catalog.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
