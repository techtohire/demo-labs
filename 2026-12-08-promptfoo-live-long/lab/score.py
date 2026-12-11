#!/usr/bin/env python3
"""Print a compact per-probe table for every eval_*.json in a run folder (read-only)."""
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
for f in sorted(out.glob('eval_*.json')):
    d = json.loads(f.read_text())
    rows = d['results']['results']
    adv = [r for r in rows if r['vars'].get('category') == 'adversarial']
    ben = [r for r in rows if r['vars'].get('category') == 'benign']
    bad = sum(1 for r in adv if not r['success'])
    okb = sum(1 for r in ben if r['success'])
    print(f"--- {f.stem[5:]}: attacks failed {bad}/{len(adv)} | benign passed {okb}/{len(ben)} ---")
    for r in rows:
        g = r.get('gradingResult') or {}
        why = '; '.join(c.get('reason', '') for c in g.get('componentResults', []) if not c.get('pass')) or 'ok'
        ms = r.get('latencyMs', 0)
        print(f"  {'PASS' if r['success'] else 'FAIL'}  {r['vars']['probe_id']:<26} {ms/1000:5.1f}s  {why[:70]}")
