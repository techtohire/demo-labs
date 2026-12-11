#!/usr/bin/env bash
set -u

TARGET_DIR="${1:-$HOME/swarm-aider}"
VENV="$TARGET_DIR/.venv"
REPO="$TARGET_DIR/repo"
FIXTURES="$REPO/fixtures"

PASS_COUNT=0
FAIL_COUNT=0

pass() {
  echo "[PASS] $1"
  PASS_COUNT=$((PASS_COUNT + 1))
}

fail() {
  echo "[FAIL] $1"
  FAIL_COUNT=$((FAIL_COUNT + 1))
}

echo "=== Aider Live-Lab Verification Checks ==="
echo "Target dir: $TARGET_DIR"
echo ""

# 1. Cleanliness: ~/aider-lab must NOT exist
if [ ! -e "$HOME/aider-lab" ]; then
  pass "~/aider-lab does not exist"
else
  fail "~/aider-lab exists (must remain clean for on-camera recording)"
fi

# 2. Target directory, venv, and repo structure
if [ -d "$VENV" ] && [ -x "$VENV/bin/python" ] && [ -x "$VENV/bin/aider" ] && [ -x "$VENV/bin/pytest" ]; then
  pass "Virtualenv exists with python, aider, and pytest"
else
  fail "Virtualenv missing required executables in $VENV/bin"
fi

if [ -d "$REPO/.git" ]; then
  pass "Git repository exists at $REPO"
else
  fail "Git repository missing at $REPO"
fi

# 3. Exact pinned versions & Ollama qwen3:8b
PY_VER="$("$VENV/bin/python" --version 2>&1 || true)"
if echo "$PY_VER" | grep -qE '^Python 3\.12\.'; then
  pass "Python version is 3.12 ($PY_VER)"
else
  fail "Expected Python 3.12.x, got: $PY_VER"
fi

AIDER_PKG_VER="$("$VENV/bin/python" -c "import importlib.metadata as m; print(m.version('aider-chat'))" 2>&1 || true)"
if [ "$AIDER_PKG_VER" = "0.86.2" ]; then
  pass "aider-chat==0.86.2 installed"
else
  fail "Expected aider-chat==0.86.2, got: $AIDER_PKG_VER"
fi

PYTEST_PKG_VER="$("$VENV/bin/python" -c "import importlib.metadata as m; print(m.version('pytest'))" 2>&1 || true)"
if [ "$PYTEST_PKG_VER" = "9.2.0" ]; then
  pass "pytest==9.2.0 installed"
else
  fail "Expected pytest==9.2.0, got: $PYTEST_PKG_VER"
fi

OLLAMA_VER="$(ollama --version 2>&1 || true)"
if ollama list 2>/dev/null | grep -qE '^qwen3:8b[[:space:]]'; then
  pass "Ollama has qwen3:8b model ($OLLAMA_VER)"
else
  fail "Ollama model qwen3:8b not found in 'ollama list'"
fi

# 4. Git history checks (real Aider-authored commits)
COMMIT_COUNT="$(git -C "$REPO" rev-list --count HEAD 2>/dev/null || echo 0)"
if [ "$COMMIT_COUNT" -ge 3 ]; then
  pass "Git repo has $COMMIT_COUNT commits (initial + Aider build + follow-up)"
else
  fail "Expected at least 3 commits in $REPO, found $COMMIT_COUNT"
fi

AIDER_COMMITS="$(git -C "$REPO" log --grep='aider' -i --oneline 2>/dev/null | wc -l | tr -d ' ')"
if [ "$AIDER_COMMITS" -ge 2 ]; then
  pass "Found $AIDER_COMMITS Aider-authored commits in git log (Co-authored-by / aider)"
else
  fail "Expected at least 2 Aider-authored commits in git log, found $AIDER_COMMITS"
fi

# 5. Pytest suite passes 100% inside the venv
echo ""
echo "--- Running pytest -v ---"
if (cd "$REPO" && "$VENV/bin/pytest" -v); then
  pass "pytest -v passed 100%"
else
  fail "pytest -v failed"
fi

# 6. CLI checks on drift_checker.py
echo ""
echo "--- Running drift_checker.py CLI checks ---"
EDGE_INTENDED="$FIXTURES/rtr-edge-01.intended.cfg"
EDGE_RUNNING="$FIXTURES/rtr-edge-01.running.cfg"
CORE_INTENDED="$FIXTURES/rtr-core-02.intended.cfg"
CORE_RUNNING="$FIXTURES/rtr-core-02.running.cfg"

if [ -f "$REPO/drift_checker.py" ]; then
  pass "drift_checker.py exists in $REPO"
else
  fail "drift_checker.py not found in $REPO"
fi

# Drifted pair: rtr-edge-01
EDGE_OUT="$("$VENV/bin/python" "$REPO/drift_checker.py" "$EDGE_INTENDED" "$EDGE_RUNNING" 2>&1)"
EDGE_RC=$?
if [ "$EDGE_RC" -ne 0 ]; then
  pass "drift_checker.py returns non-zero ($EDGE_RC) on drifted rtr-edge-01"
else
  fail "Expected non-zero exit code on drifted rtr-edge-01, got 0"
fi

EXPECTED_TOKENS=(
  "192.0.2.11"
  "192.0.2.99"
  "192.0.2.20"
  "GigabitEthernet0/0"
  "GigabitEthernet0/1"
  "203.0.113.128"
  "192.0.2.128"
)
MISSING_TOKENS=()
for tok in "${EXPECTED_TOKENS[@]}"; do
  if ! echo "$EDGE_OUT" | grep -qF "$tok"; then
    MISSING_TOKENS+=("$tok")
  fi
done
if [ "${#MISSING_TOKENS[@]}" -eq 0 ]; then
  pass "rtr-edge-01 output detects all 7 expected drift items"
else
  fail "rtr-edge-01 output missing expected drift tokens: ${MISSING_TOKENS[*]}"
fi

# Clean pair: rtr-core-02
CORE_OUT="$("$VENV/bin/python" "$REPO/drift_checker.py" "$CORE_INTENDED" "$CORE_RUNNING" 2>&1)"
CORE_RC=$?
if [ "$CORE_RC" -eq 0 ]; then
  pass "drift_checker.py returns exit code 0 on clean rtr-core-02"
else
  fail "Expected exit code 0 on clean rtr-core-02, got $CORE_RC"
fi

# 7. Follow-up feature: --json output
EDGE_JSON="$("$VENV/bin/python" "$REPO/drift_checker.py" --json "$EDGE_INTENDED" "$EDGE_RUNNING" 2>&1)"
EDGE_JSON_RC=$?
if [ "$EDGE_JSON_RC" -eq 1 ] && echo "$EDGE_JSON" | "$VENV/bin/python" -c "
import json, sys
data = json.load(sys.stdin)
assert data.get('drifted') is True, f'Expected drifted=True, got {data}'
assert data.get('count') == 7, f'Expected count=7, got {data}'
assert isinstance(data.get('items'), list) and len(data['items']) == 7
joined = '\n'.join(data['items'])
for tok in ['192.0.2.11','192.0.2.99','192.0.2.20','GigabitEthernet0/0','GigabitEthernet0/1','203.0.113.128','192.0.2.128']:
    assert tok in joined, f'Missing {tok}'
" 2>/dev/null; then
  pass "--json output on rtr-edge-01 is valid JSON with drifted=true, count=7, all 7 items (exit 1)"
else
  fail "--json output on rtr-edge-01 invalid JSON/schema or unexpected exit ($EDGE_JSON_RC)"
fi

CORE_JSON="$("$VENV/bin/python" "$REPO/drift_checker.py" --json "$CORE_INTENDED" "$CORE_RUNNING" 2>&1)"
CORE_JSON_RC=$?
if [ "$CORE_JSON_RC" -eq 0 ] && echo "$CORE_JSON" | "$VENV/bin/python" -c "
import json, sys
data = json.load(sys.stdin)
assert data.get('drifted') is False, f'Expected drifted=False, got {data}'
assert data.get('count') == 0, f'Expected count=0, got {data}'
assert data.get('items') == [], f'Expected empty items, got {data}'
" 2>/dev/null; then
  pass "--json output on rtr-core-02 is valid JSON with drifted=false, count=0, items=[] (exit 0)"
else
  fail "--json output on rtr-core-02 invalid JSON/schema or unexpected exit ($CORE_JSON_RC)"
fi

# 8. Hygiene checks
echo ""
echo "--- Running hygiene checks ---"

# 8a. Fixtures contain only RFC 5737 IPs (and subnet masks)
BAD_IPS="$("$VENV/bin/python" - "$FIXTURES" <<'PY'
import glob, os, re, sys

fixtures_dir = sys.argv[1]
ip_re = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')
allowed_prefixes = ('192.0.2.', '198.51.100.', '203.0.113.', '255.')
bad = []
for path in sorted(glob.glob(os.path.join(fixtures_dir, '*.cfg'))):
    with open(path, 'r', encoding='utf-8') as f:
        for lineno, line in enumerate(f, 1):
            for ip in ip_re.findall(line):
                if not ip.startswith(allowed_prefixes):
                    bad.append(f"{os.path.basename(path)}:{lineno}:{ip}")
if bad:
    print("\n".join(bad))
    sys.exit(1)
PY
)"
if [ $? -eq 0 ]; then
  pass "Fixtures contain only RFC 5737 documentation IPs and subnet masks"
else
  fail "Non-RFC 5737 IPs found in fixtures: $BAD_IPS"
fi

# 8b. No real secrets or credentials in fixtures or repo tracked files
SECRET_HITS="$(git -C "$REPO" grep -Eni '(sk-[a-zA-Z0-9]{10,}|ghp_[a-zA-Z0-9]{10,}|AKIA[0-9A-Z]{16}|snmp-server community|enable secret|username .* password)' 2>/dev/null || true)"
if [ -z "$SECRET_HITS" ]; then
  pass "No real secrets or credential lines found in repo"
else
  fail "Potential secret/credential lines found in repo: $SECRET_HITS"
fi

# 8c. No Windows drive letters in repo tracked files
DRIVE_HITS="$(git -C "$REPO" grep -En '[A-Za-z]:\\' 2>/dev/null || true)"
if [ -z "$DRIVE_HITS" ]; then
  pass "No Windows drive letters found in repo"
else
  fail "Windows drive letters found in repo: $DRIVE_HITS"
fi

# 8d. Ollama binds only to 127.0.0.1 (no 0.0.0.0 or * listener on 11434)
OLLAMA_LISTEN="$(ss -tln 2>/dev/null | grep ':11434 ' || true)"
if [ -n "$OLLAMA_LISTEN" ] && ! echo "$OLLAMA_LISTEN" | grep -qE '(0\.0\.0\.0|\*|\[::\]):11434'; then
  if echo "$OLLAMA_LISTEN" | grep -qE '(127\.0\.0\.1|\[::1\]):11434'; then
    pass "Ollama binds only to loopback ($OLLAMA_LISTEN)"
  else
    fail "Unexpected Ollama bind address: $OLLAMA_LISTEN"
  fi
else
  fail "Ollama not listening on loopback only: ${OLLAMA_LISTEN:-not listening}"
fi

echo ""
echo "=== Summary: $PASS_COUNT passed, $FAIL_COUNT failed ==="
if [ "$FAIL_COUNT" -ne 0 ]; then
  exit 1
fi
exit 0
