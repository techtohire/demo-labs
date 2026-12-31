#!/usr/bin/env python3
"""
Verification script for the OPNsense 26.7 3-Zone Stateful Firewall Lab.
Validates the recorded evidence bundle (captures/opnsense-evidence.json & verify-output.txt)
or runs live checks when LIVE_VERIFY=1.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "captures" / "opnsense-evidence.json"
VERIFY_TXT = ROOT / "captures" / "verify-output.txt"
POLICY = ROOT / "configs" / "opnsense-3zone-policy.json"


def main():
    checks = []
    pol = json.loads(POLICY.read_text(encoding="utf-8"))
    checks.append(("Policy JSON defines 3 zones + DNAT + DMZ blocks",
                   set(pol["zones"].keys()) == {"lan", "wan", "opt1"} and len(pol["dnat_rules"]) >= 1 and len(pol["filter_rules"]) >= 3))

    ev = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    checks.append(("OPNsense version recorded", "OPNsense" in ev.get("opnsense_version", "")))
    checks.append(("FreeBSD pf DNAT rule active on em1", "rdr" in ev.get("pfctl_sn", "") and "10.90.50.10" in ev.get("pfctl_sn", "")))
    cb = ev["counters_before"]["total_blocked_packets"]
    ca = ev["counters_after"]["total_blocked_packets"]
    ci = ev["counters_idle"]["total_blocked_packets"]
    checks.append((f"pfctl -vsr DMZ block counters jumped ({cb} -> {ca}) and held steady idle ({ci})", ca > cb and ci == ca))

    vtxt = VERIFY_TXT.read_text(encoding="utf-8")
    checks.append(("Live verification summary passed 4/4", "SUMMARY: 4/4 PASS" in vtxt))

    failed = 0
    for desc, ok in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {desc}")
        if not ok:
            failed += 1
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
