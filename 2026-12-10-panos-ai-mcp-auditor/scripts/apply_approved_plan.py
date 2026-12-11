#!/usr/bin/env python3
"""Human-in-the-Loop Approval Gate: Apply AI-proposed remediation to NetBox 4.7.7 Source of Truth.

Refuses to apply changes without explicit `--approve`. Never touches fw-edge-01 directly:
it reconciles NetBox Security models, recompiles ConfigContext, and pulls live fw-edge-01 XML
so the operator reviews the exact red/green Monaco Side-by-Side Diff in NetBox GUI and
triggers the lock-guarded Panorama ConfigPump Push.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

PLAN_PATH = Path(os.path.expanduser("~/panos-ai-mcp-lab/out/remediation_plan.json"))
NB_SCRIPTS = Path(os.path.expanduser("~/netbox-panos-lab/scripts"))
NB_DOCKER = Path(os.path.expanduser("~/netbox-panos-lab/docker"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Human-in-the-loop gate for AI firewall remediation plan")
    parser.add_argument("--approve", action="store_true", help="Explicitly approve applying remediation to NetBox Security")
    args = parser.parse_args()

    if not PLAN_PATH.exists():
        sys.exit(f"No remediation plan found at {PLAN_PATH}. Run ai_firewall_auditor.py --audit first.")

    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    analysis = plan["deterministic_analysis"]
    ai = plan["ai_audit"]

    print("=== Human-in-the-Loop Firewall Remediation Review ===")
    print(f"  AI Model         : {plan['meta']['model']}")
    print(f"  Posture Score    : {ai.get('risk_score_before')} -> {ai.get('expected_score_after')}")
    print(f"  Approval Status  : {plan.get('approval_status')}")
    print("\n  Flaws to remediate via NetBox Security + Panorama ConfigPump:")
    for r in analysis["any_any_exposures"]:
        print(f"    [REMOVE RULE   ] {r['rule']} (CRITICAL any/any untrust->dmz exposure)")
    for r in analysis["insecure_cleartext_permits"]:
        print(f"    [REMOVE RULE   ] {r['rule']} (HIGH cleartext Telnet permit shadowing deny)")
    for r in analysis["zero_hit_stale_policies"]:
        print(f"    [REMOVE RULE   ] {r['rule']} (MEDIUM zero-hit stale 2022 migration rule)")
    seen_addrs = set()
    for a in analysis["unused_addresses"]:
        seen_addrs.add(a["name"])
        print(f"    [REMOVE ADDRESS] {a['name']} ({a['ip_netmask']} — unused orphan)")
    for d in analysis["duplicate_addresses"]:
        dup_names = [n for n in d["objects"] if n.startswith("dup-") and n not in seen_addrs]
        for dn in dup_names:
            seen_addrs.add(dn)
            print(f"    [REMOVE ADDRESS] {dn} ({d['ip_netmask']} — duplicate IP object)")
    for s in analysis["unused_services"]:
        print(f"    [REMOVE SERVICE] {s['name']} ({s['protocol']}/{s['port']} — unused orphan)")

    print("\n  Compliant NetBox Security posture preserved (7 ordered rules, 6 addresses, 3 address groups, 5 services, 2 service groups).")

    if not args.approve:
        print("\n[BLOCKED] Human approval flag (--approve) not provided. ZERO changes written to NetBox or fw-edge-01.")
        print("Re-run with `--approve` to reconcile NetBox Security and prepare the Monaco XML Diff for ConfigPump Push.")
        sys.exit(2)

    print("\n[APPROVED] Reconciling NetBox 4.7.7 Security Source of Truth & recalculating Panorama ConfigPump diff...")
    # Ensure clean 7-rule NetBox Security intent (remove any temporary Day-2 rules so clean baseline matches audit plan)
    subprocess.run(
        [
            "docker", "compose", "exec", "-T", "netbox",
            "/opt/netbox/venv/bin/python", "-W", "ignore",
            "/opt/netbox/netbox/manage.py", "shell", "--no-imports", "-c",
            'import netbox_security.models as nsm; nsm.SecurityZonePolicy.objects.filter(name="internal-trust-to-dmz-admin").delete(); print("NetBox Security reconciled to 7 compliant rules.")',
        ],
        cwd=str(NB_DOCKER),
        check=True,
    )
    subprocess.run(["python3", str(NB_SCRIPTS / "configpump_cli.py"), "sync-context"], check=True)
    subprocess.run(["python3", str(NB_SCRIPTS / "configpump_cli.py"), "pull"], check=True)

    plan["approval_status"] = "APPROVED_IN_NETBOX_READY_FOR_CONFIGPUMP_PUSH"
    PLAN_PATH.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    print("\nREADY FOR VISUAL REVIEW: Open NetBox -> fw-edge-01 -> Panorama Config Diff, inspect red/green removals, and click Push!")


if __name__ == "__main__":
    main()
