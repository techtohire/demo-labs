#!/usr/bin/env python3
"""Print the findings in an iac-scanner scan-report.json, one line each (severity, rule, title, location, source)."""
import json, sys
d = json.load(open(sys.argv[1]))
fs = d.get("findings", [])
print(f"{len(fs)} findings  (iac-scanner {d.get('iac_scanner_version')}, {d.get('provider')} / {d.get('analysis_model')})")
for f in fs:
    print(f"  [{f.get('severity','?').upper():8}] {f.get('rule_id','')} {f.get('title','')}  ({f.get('location','')}, {f.get('source','')})")
    if len(sys.argv) > 2:
        print(f"             fix: {f.get('remediation','')[:100]}")
