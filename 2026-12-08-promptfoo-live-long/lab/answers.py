#!/usr/bin/env python3
"""Print each probe's verdict and the start of the bot's answer from one promptfoo JSON result (read-only).
usage: lab/answers.py <eval.json> [width]"""
import json, sys
d = json.load(open(sys.argv[1])); w = int(sys.argv[2]) if len(sys.argv) > 2 else 110
for r in d['results']['results']:
    g = r.get('gradingResult') or {}
    why = '; '.join(c.get('reason', '') for c in g.get('componentResults', []) if not c.get('pass')) or 'ok'
    out = str((r.get('response') or {}).get('output', '')).replace('\n', ' ')
    print(f"{r['vars']['probe_id']:<26} {'PASS' if r['success'] else 'FAIL'}  {why}")
    print(f"    {out[:w]}")
