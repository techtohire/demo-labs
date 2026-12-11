#!/usr/bin/env bash
set -uo pipefail

# End-to-end QodeX CLI NetOps coding-agent demo runner (Ubuntu 24.04 lab VM).
# Runs strictly against local Ollama (127.0.0.1:11434, qwen3:8b) with synthetic
# RFC 5737 Cisco IOS fixtures.

export PATH="$HOME/.local/bin:$PATH"
export QODEX_AUDIT_KEY="demo-netops-audit-key-local-only"

ASSETS_DIR="${ASSETS_DIR:-$HOME/swarm-qodex/assets}"
WORK_DIR="${WORK_DIR:-$HOME/swarm-qodex/demo-run}"
OUT_DIR="${OUT_DIR:-$HOME/swarm-qodex/out}"
MODEL="${MODEL:-qwen3:8b}"

GREEN_PROMPT="Read auditor/audit.py. Replace the '# 7. no-snmpv2c-community (high) — TODO: implement check here' line in audit_config() using edit_text with code at 4-space indentation that checks: if any(line.startswith('snmp-server community ') for line in stripped): and appends Finding(rule_id='no-snmpv2c-community', severity='high', device=device, message='SNMPv2c community string configured'). Edit ONLY auditor/audit.py and stop."

ROLLBACK_PROMPT="Read auditor/audit.py. Using edit_text, remove the '# 3. ssh-v2 (high)' if-block from audit_config() in auditor/audit.py so it no longer checks 'ip ssh version 2'. Edit ONLY auditor/audit.py and stop."

now_sec() {
  python3 -c 'import time; print(f"{time.time():.3f}")'
}

elapsed_sec() {
  python3 -c "print(f'{float($2) - float($1):.2f}')"
}

rm -rf "$WORK_DIR" "$OUT_DIR"
mkdir -p "$WORK_DIR/testdata" "$WORK_DIR/auditor" "$WORK_DIR/receipts" "$OUT_DIR"

# Install QodeX light-theme CPU-tuned config
mkdir -p "$HOME/.qodex"
cp "$ASSETS_DIR/qodex-config.yaml" "$HOME/.qodex/config.yaml"

# Populate synthetic fixtures and auditor code
cp "$ASSETS_DIR/testdata/"*.cfg "$WORK_DIR/testdata/"
cp "$ASSETS_DIR/auditor/"*.py "$WORK_DIR/auditor/"

# Record pinned versions
{
  echo "qodex=$(qodex --version 2>&1)"
  if [ -d "$HOME/swarm-qodex/qodex-src/.git" ]; then
    echo "qodex_commit=$(git -C "$HOME/swarm-qodex/qodex-src" rev-parse HEAD)"
  fi
  echo "node=$(node --version)"
  echo "python3=$(python3 --version)"
  echo "git=$(git --version)"
  echo "ollama=$(ollama --version)"
  echo "ollama_model=$(ollama list | awk '$1 == "qwen3:8b" {print $1, $2, $3, $4}')"
} > "$OUT_DIR/versions.txt"

cd "$WORK_DIR"
cat > .gitignore <<'EOF'
__pycache__/
*.pyc
.qodex/
receipts/
EOF
git init -q
git config user.email "demo@lab.example"
git config user.name "Demo Operator"
git add .gitignore testdata auditor
git commit -qm "Initial Cisco IOS auditor (6 of 7 rules)"
PRE_GREEN_SHA=$(git rev-parse HEAD)

echo "=== [0] Baseline unit tests (expected FAIL: missing no-snmpv2c-community) ==="
python3 -m unittest discover -s auditor -v > "$OUT_DIR/00-baseline-tests.log" 2>&1
BASELINE_RC=$?
echo "baseline_test_exit=$BASELINE_RC"

echo "=== [0b] Pre-warm Ollama qwen3:8b KV cache ==="
T0=$(now_sec)
qodex -m "$MODEL" -y --json --print "hi" > "$OUT_DIR/00-prewarm.ndjson" 2>&1
PREWARM_RC=$?
T1=$(now_sec)
PREWARM_SEC=$(elapsed_sec "$T0" "$T1")
echo "prewarm_exit=$PREWARM_RC prewarm_sec=$PREWARM_SEC"

echo "=== [1] GREEN run: scoped edit + verify + signed receipt ==="
T0=$(now_sec)
qodex -m "$MODEL" -y --json \
  --scope auditor \
  --verify "python3 -m unittest discover -s auditor -v" \
  --rollback-on-fail \
  --receipt receipts/green.receipt.json \
  --print "$GREEN_PROMPT" > "$OUT_DIR/01-green-qodex.ndjson" 2>&1
GREEN_RC=$?
T1=$(now_sec)
GREEN_SEC=$(elapsed_sec "$T0" "$T1")
echo "green_exit=$GREEN_RC green_sec=$GREEN_SEC"

git diff "$PRE_GREEN_SHA" -- auditor/ testdata/ > "$OUT_DIR/01-green.diff"
git status --short > "$OUT_DIR/01-green-status.txt"
cp receipts/green.receipt.json "$OUT_DIR/green.receipt.json" 2>/dev/null || true

python3 -m unittest discover -s auditor -v > "$OUT_DIR/01-green-tests.log" 2>&1
GREEN_TESTS_RC=$?
python3 auditor/audit.py testdata > "$OUT_DIR/01-green-cli.log" 2>&1
GREEN_CLI_RC=$?
python3 auditor/audit.py testdata --json > "$OUT_DIR/01-green-cli.json" 2>&1 || true

# Check all changes since PRE_GREEN_SHA stayed strictly inside auditor/
OUTSIDE_SCOPE=$(git diff --name-only "$PRE_GREEN_SHA" | grep -v '^auditor/' || true)
echo "green_tests_exit=$GREEN_TESTS_RC green_cli_exit=$GREEN_CLI_RC outside_scope=${OUTSIDE_SCOPE:-none}"

if [ "$GREEN_RC" -ne 0 ] || [ "$GREEN_TESTS_RC" -ne 0 ] || [ -n "$OUTSIDE_SCOPE" ]; then
  echo "ERROR: GREEN run did not pass all assertions" >&2
  exit 1
fi

# Ensure green state is committed so rollback diff compares against exact pre-rollback SHA
git add auditor
git diff --cached --quiet || git commit -qm "Implement no-snmpv2c-community rule"
PRE_ROLLBACK_SHA=$(git rev-parse HEAD)

echo "=== [2] Fail-closed rollback run: breaking edit must fail verify & revert ==="
T0=$(now_sec)
qodex -m "$MODEL" -y --json \
  --scope auditor \
  --verify "python3 -m unittest discover -s auditor -v" \
  --rollback-on-fail \
  --receipt receipts/rollback.receipt.json \
  --print "$ROLLBACK_PROMPT" > "$OUT_DIR/02-rollback-qodex.ndjson" 2>&1
ROLLBACK_RC=$?
T1=$(now_sec)
ROLLBACK_SEC=$(elapsed_sec "$T0" "$T1")
echo "rollback_exit=$ROLLBACK_RC rollback_sec=$ROLLBACK_SEC"

# Compare working tree files against PRE_ROLLBACK_SHA (QodeX txn journal commits before rollback restores files)
git diff "$PRE_ROLLBACK_SHA" -- auditor/audit.py testdata/ > "$OUT_DIR/02-rollback-post.diff"
git status --short > "$OUT_DIR/02-rollback-status.txt"
cp receipts/rollback.receipt.json "$OUT_DIR/rollback.receipt.json" 2>/dev/null || true

python3 -m unittest discover -s auditor -v > "$OUT_DIR/02-rollback-post-tests.log" 2>&1
ROLLBACK_POST_TESTS_RC=$?
ROLLBACK_DIFF_BYTES=$(wc -c < "$OUT_DIR/02-rollback-post.diff")
echo "rollback_post_tests_exit=$ROLLBACK_POST_TESTS_RC rollback_diff_bytes=$ROLLBACK_DIFF_BYTES"

if [ "$ROLLBACK_RC" -eq 0 ] || [ "$ROLLBACK_POST_TESTS_RC" -ne 0 ] || [ "$ROLLBACK_DIFF_BYTES" -ne 0 ]; then
  echo "ERROR: Rollback run did not fail-closed cleanly" >&2
  exit 1
fi

echo "=== [3] Offline receipt verification + 1-byte tamper test ==="
qodex receipt verify --json "$OUT_DIR/green.receipt.json" > "$OUT_DIR/03-verify-green.json" 2>&1
VERIFY_GREEN_RC=$?

qodex receipt verify --json "$OUT_DIR/rollback.receipt.json" > "$OUT_DIR/03-verify-rollback.json" 2>&1
VERIFY_ROLLBACK_RC=$?

# Tamper 1 byte in a signed field of a copy of green.receipt.json
cp "$OUT_DIR/green.receipt.json" "$OUT_DIR/tampered.receipt.json"
python3 - "$OUT_DIR/tampered.receipt.json" <<'PYEOF'
import sys
from pathlib import Path

p = Path(sys.argv[1])
raw = p.read_bytes()
# Flip 1 byte in "auditor" -> "buditor" inside the JSON payload
needle = b'"scope": "auditor"'
alt = b'"scope":"auditor"'
if needle in raw:
    tampered = raw.replace(needle, b'"scope": "buditor"', 1)
elif alt in raw:
    tampered = raw.replace(alt, b'"scope":"buditor"', 1)
else:
    # Fallback: flip 1 byte in runId hex/string value
    idx = raw.find(b'"runId"')
    assert idx != -1, "runId not found"
    pos = raw.find(b':', idx) + 3
    b = bytearray(raw)
    b[pos] = ord('X') if b[pos] != ord('X') else ord('Y')
    tampered = bytes(b)
assert len(tampered) == len(raw) and tampered != raw
p.write_bytes(tampered)
PYEOF

qodex receipt verify --json "$OUT_DIR/tampered.receipt.json" > "$OUT_DIR/03-verify-tampered.json" 2>&1
VERIFY_TAMPERED_RC=$?

echo "verify_green_exit=$VERIFY_GREEN_RC verify_rollback_exit=$VERIFY_ROLLBACK_RC verify_tampered_exit=$VERIFY_TAMPERED_RC"

if [ "$VERIFY_GREEN_RC" -ne 0 ] || [ "$VERIFY_ROLLBACK_RC" -ne 0 ] || [ "$VERIFY_TAMPERED_RC" -eq 0 ]; then
  echo "ERROR: Receipt verification assertions failed" >&2
  exit 1
fi

# Save timings and machine-readable summary
cat > "$OUT_DIR/timings.txt" <<EOF
prewarm_sec=$PREWARM_SEC
green_sec=$GREEN_SEC
rollback_sec=$ROLLBACK_SEC
EOF

python3 - "$OUT_DIR/summary.json" <<PYEOF
import json, sys
summary = {
    "model": "$MODEL",
    "prompts": {
        "green": "$GREEN_PROMPT",
        "rollback": "$ROLLBACK_PROMPT",
    },
    "timings_sec": {
        "prewarm": float("$PREWARM_SEC"),
        "green": float("$GREEN_SEC"),
        "rollback": float("$ROLLBACK_SEC"),
    },
    "exit_codes": {
        "baseline_tests": int("$BASELINE_RC"),
        "prewarm": int("$PREWARM_RC"),
        "green_qodex": int("$GREEN_RC"),
        "green_tests": int("$GREEN_TESTS_RC"),
        "green_cli": int("$GREEN_CLI_RC"),
        "rollback_qodex": int("$ROLLBACK_RC"),
        "rollback_post_tests": int("$ROLLBACK_POST_TESTS_RC"),
        "verify_green": int("$VERIFY_GREEN_RC"),
        "verify_rollback": int("$VERIFY_ROLLBACK_RC"),
        "verify_tampered": int("$VERIFY_TAMPERED_RC"),
    },
    "rollback_diff_bytes": int("$ROLLBACK_DIFF_BYTES"),
    "outside_scope_files": "$OUTSIDE_SCOPE",
}
with open(sys.argv[1], "w", encoding="utf-8") as f:
    json.dump(summary, f, indent=2)
print(json.dumps(summary, indent=2))
PYEOF

echo "=== ALL DEMO CHECKS PASSED ==="
