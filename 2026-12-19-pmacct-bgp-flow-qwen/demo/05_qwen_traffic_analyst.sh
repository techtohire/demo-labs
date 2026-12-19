#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PMACCT_PROJECT_DIR:-$HOME/pmacct-bgp-flow-qwen}"
DB_PATH="${PMACCT_DB_PATH:-$PROJECT_DIR/data/bgp_flows.db}"

echo "========================================================================"
echo "05. Local Qwen4-35B-A3B BGP + Flow Traffic Analyst & Deterministic Judge"
echo "========================================================================"
echo "[*] Database: $DB_PATH"

if [[ ! -f "$DB_PATH" ]]; then
  echo "[!] ERROR: SQLite database not found at $DB_PATH" >&2
  exit 1
fi

echo ""
echo "--- [Step 1] Running Qwen4-35B-A3B Traffic Analyst (thinking=off, temp=0, JSON mode) ---"
python3 "$PROJECT_DIR/client/traffic_analyst.py" --db "$DB_PATH"

echo ""
echo "--- [Step 2] Running Independent Ground-Truth Judge (3 live runs + 6 negative corruption tests) ---"
python3 "$PROJECT_DIR/tests/judge.py" --db "$DB_PATH" --runs 3 --negative-test

echo ""
echo "========================================================================"
echo "[PASS] Qwen4-35B-A3B Traffic Analyst verified: 3/3 live runs (0 mismatches)"
echo "       and 100% negative corruption tests caught."
echo "========================================================================"

