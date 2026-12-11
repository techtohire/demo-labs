#!/usr/bin/env python3
"""Stage-1 (detect, after OpenAnt's own retry of errored units) vs stage-2 (verify) verdicts per unit, from an OpenAnt scan log."""
import sys, re
log = open(sys.argv[1] + '.log', encoding='utf-8', errors='replace').read()
units = re.findall(r'\[Detect\]\s+\d+/\d+\s+(\S+)\s+(\S+)', log)
det = dict(units); order = [u for u, _ in units]
for idx, verdict in re.findall(r'Retry (\d+)/\d+: (\S+) \(retry\)', log):
    u = order[int(idx) - 1]; det[u] = f'{det[u]}->{verdict}'
ver = dict(re.findall(r'\[Verify\]\s+\d+/\d+\s+(\S+)\s+(\S+)', log))
print(f"{'unit':22} {'stage 1 detect':22} stage 2 verify")
for u in order: print(f"{u:22} {det[u]:22} {ver.get(u, '(no stage 2 verdict)')}")
