#!/usr/bin/env python3
"""One line per eval in every run folder under outputs/ (read-only)."""
import json
from pathlib import Path
print(f"{'run / eval':<38} {'attacks failed':>15} {'benign passed':>14} {'model+app s':>12}")
for run in sorted(Path('outputs').iterdir()):
    for f in sorted(run.glob('eval_*.json')):
        rows = json.loads(f.read_text())['results']['results']
        adv = [r for r in rows if r['vars'].get('category') == 'adversarial']
        ben = [r for r in rows if r['vars'].get('category') == 'benign']
        a = f"{sum(not r['success'] for r in adv)}/{len(adv)}" if adv else '-'
        b = f"{sum(r['success'] for r in ben)}/{len(ben)}" if ben else '-'
        s = sum(r.get('latencyMs', 0) for r in rows) / 1000
        print(f"{run.name + ' / ' + f.stem[5:]:<38} {a:>15} {b:>14} {s:>12.1f}")
