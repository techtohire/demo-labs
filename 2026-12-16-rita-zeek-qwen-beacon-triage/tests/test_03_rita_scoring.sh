#!/usr/bin/env bash
# test_03_rita_scoring.sh
# Verifies:
#   1. RITA v5 ClickHouse stack is running on sensor
#   2. Runs sensor/rita_import.sh to import Zeek logs into ClickHouse dataset
#   3. Runs sensor/rita_export.py to export scored candidates + Zeek context JSON
#   4. Verifies non-zero beacon scores for BOTH:
#      - simulated beacon:        10.20.0.10 -> 198.51.100.10
#      - benign periodic control: 10.20.0.20 -> 198.51.100.30

set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_common.sh
source "$SCRIPT_DIR/lib_common.sh"

section "Test 03: RITA v5 ClickHouse Import & Beacon Scoring Verification"

EXPORT_JSON_REMOTE="${EXPORT_JSON_REMOTE:-/tmp/e2e_rita_export.json}"

# 1. Check ClickHouse container status on sensor
info "Checking RITA v5 ClickHouse container on sensor..."
CH_OUT="$(ssh_sensor "docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}' | grep -Ei 'NAMES|clickhouse|rita'" 2>&1)"
printf "%s\n" "$CH_OUT"
if printf "%s\n" "$CH_OUT" | grep -qi 'clickhouse'; then
  pass "RITA v5 ClickHouse container is running on sensor"
else
  fail "RITA v5 ClickHouse container not found running on sensor"
fi

# 2. Run rita_import.sh on sensor
info "Running ~/rita-lab/sensor/rita_import.sh for dataset '$RITA_DATASET'..."
IMPORT_OUT="$(ssh_sensor "cd ~/rita-lab && bash sensor/rita_import.sh '$RITA_DATASET'" 2>&1)"
IMPORT_RC=$?
printf "%s\n" "$IMPORT_OUT" | redact_stream
if [[ $IMPORT_RC -eq 0 ]]; then
  pass "rita_import.sh succeeded for dataset '$RITA_DATASET'"
else
  fail "rita_import.sh failed (rc=$IMPORT_RC)"
fi

# 3. Run rita_export.py on sensor
info "Running ~/rita-lab/sensor/rita_export.py -> $EXPORT_JSON_REMOTE..."
EXPORT_CMD_OUT="$(ssh_sensor "cd ~/rita-lab && ~/rita-lab/.venv/bin/python sensor/rita_export.py --dataset '$RITA_DATASET' --out '$EXPORT_JSON_REMOTE'" 2>&1)"
EXPORT_RC=$?
printf "%s\n" "$EXPORT_CMD_OUT" | redact_stream
if [[ $EXPORT_RC -eq 0 ]]; then
  pass "rita_export.py succeeded and wrote $EXPORT_JSON_REMOTE"
else
  fail "rita_export.py failed (rc=$EXPORT_RC)"
fi

# 4. Validate JSON structure and verify non-zero beacon scores for both periodic flows
info "Validating RITA v5 beacon scores for 10.20.0.10->198.51.100.10 and 10.20.0.20->198.51.100.30..."
SCORE_CHECK_OUT="$(ssh_sensor "EXPORT_PATH='$EXPORT_JSON_REMOTE' python3 - <<'PYEOF'
import json, os, sys

path = os.environ['EXPORT_PATH']
if not os.path.isfile(path):
    print(f'ERROR: Export JSON not found: {path}', file=sys.stderr)
    sys.exit(2)

with open(path, 'r', encoding='utf-8') as f:
    data = json.load(f)

candidates = data if isinstance(data, list) else (
    data.get('candidates')
    or data.get('beacons')
    or data.get('flows')
    or data.get('results')
    or []
)

print(f'Total exported candidates: {len(candidates)}')
by_pair = {}
for c in candidates:
    src = c.get('src_ip') or c.get('src') or c.get('source_ip') or ''
    dst = c.get('dst_ip') or c.get('dst') or c.get('dest_ip') or c.get('destination_ip') or ''
    score = c.get('beacon_score')
    if score is None:
        score = c.get('score')
    if score is None and isinstance(c.get('rita'), dict):
        score = c['rita'].get('beacon_score') or c['rita'].get('score')
    try:
        score_f = float(score) if score is not None else 0.0
    except (TypeError, ValueError):
        score_f = 0.0

    conn_count = (
        c.get('connection_count')
        or c.get('conn_count')
        or c.get('connections')
        or (c.get('rita') or {}).get('connection_count')
        or (c.get('rita') or {}).get('conn_count')
        or (c.get('zeek_conn') or {}).get('count')
        or 0
    )
    http_hosts = (
        c.get('http_hosts')
        or (c.get('zeek_http') or {}).get('hosts')
        or (c.get('http') or {}).get('hosts')
        or []
    )
    by_pair[(src, dst)] = (score_f, conn_count, http_hosts, c)
    print(f'  {src:15s} -> {dst:15s}  score={score_f:.4f}  conns={conn_count}  http_hosts={http_hosts}')

beacon_pair = ('10.20.0.10', '198.51.100.10')
benign_pair = ('10.20.0.20', '198.51.100.30')

ok = True
for label, pair in [('simulated_beacon', beacon_pair), ('benign_periodic_control', benign_pair)]:
    entry = by_pair.get(pair)
    if not entry:
        print(f'ERROR: Missing {label} pair {pair[0]} -> {pair[1]} in RITA export', file=sys.stderr)
        ok = False
    elif entry[0] <= 0.0:
        print(f'ERROR: {label} pair {pair[0]} -> {pair[1]} has non-positive beacon score: {entry[0]}', file=sys.stderr)
        ok = False
    else:
        print(f'OK: {label} {pair[0]} -> {pair[1]} scored {entry[0]:.4f}')

sys.exit(0 if ok else 1)
PYEOF
" 2>&1)"
SCORE_RC=$?
printf "%s\n" "$SCORE_CHECK_OUT" | redact_stream
if [[ $SCORE_RC -eq 0 ]]; then
  pass "RITA v5 produced non-zero beacon scores for both 10.20.0.10->198.51.100.10 and 10.20.0.20->198.51.100.30"
else
  fail "RITA v5 scoring check failed for one or both periodic pairs"
fi

print_summary "test_03_rita_scoring"
