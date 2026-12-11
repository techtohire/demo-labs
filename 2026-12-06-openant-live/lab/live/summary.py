#!/usr/bin/env python3
"""Print stage-1 (detect) vs stage-2 (verify) verdicts per unit from an OpenAnt output folder."""
import json, sys, re
log = open(sys.argv[1] + '.log', encoding='utf-8', errors='replace').read()
det = dict(re.findall(r'\[Detect\]\s+\d+/\d+\s+(\S+)\s+(\S+)', log))
ver = dict(re.findall(r'\[Verify\]\s+\d+/\d+\s+(\S+)\s+(\S+)', log))
print(f"{'unit':28} {'stage 1 detect':16} stage 2 verify")
for u in det: print(f"{u:28} {det[u]:16} {ver.get(u, '(not verified)')}")
