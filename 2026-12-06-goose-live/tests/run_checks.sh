#!/usr/bin/env bash
set -uo pipefail

# Live verification checks for the Goose + Ollama NetOps subnet auditor lab.
# Runs inside the Ubuntu 24.04 lab VM against ~/swarm-goose.

export PATH="$HOME/.local/bin:$PATH"

LAB_DIR="${LAB_DIR:-$HOME/swarm-goose}"
DEMO_DIR="$LAB_DIR/demo"
EVIDENCE_DIR="$LAB_DIR/raw_evidence"
CONFIG_FILE="$HOME/.config/goose/config.yaml"
SECRETS_FILE="$HOME/.config/goose/secrets.yaml"
AUDITOR="$DEMO_DIR/subnet_auditor.py"

# Locate testdata fixtures inside the lab directory
if [ -f "$DEMO_DIR/testdata/inventory_clean.json" ]; then
    TESTDATA_DIR="$DEMO_DIR/testdata"
elif [ -f "$LAB_DIR/testdata/inventory_clean.json" ]; then
    TESTDATA_DIR="$LAB_DIR/testdata"
else
    TESTDATA_DIR="$LAB_DIR/testdata"
fi

# Load pinned versions from lab/versions.env if available, else use pinned defaults
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/../lab/versions.env" ]; then
    # shellcheck disable=SC1091
    source "$SCRIPT_DIR/../lab/versions.env"
elif [ -f "$LAB_DIR/versions.env" ]; then
    # shellcheck disable=SC1091
    source "$LAB_DIR/versions.env"
fi

EXPECTED_GOOSE_CLI_VERSION="${GOOSE_CLI_VERSION:-1.61.1}"
EXPECTED_OLLAMA_HOST="${OLLAMA_HOST:-http://127.0.0.1:11434}"
EXPECTED_OLLAMA_MODEL="${OLLAMA_MODEL:-qwen3:8b}"
EXPECTED_OLLAMA_DIGEST="${OLLAMA_MODEL_DIGEST:-500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41}"

PASS_COUNT=0
FAIL_COUNT=0

pass() {
    PASS_COUNT=$((PASS_COUNT + 1))
    printf '[PASS] %s\n' "$1"
}

fail() {
    FAIL_COUNT=$((FAIL_COUNT + 1))
    printf '[FAIL] %s\n' "$1"
}

echo "=== Goose NetOps Lab Verification Checks ==="

# 1. Workspace isolation: ~/goose-lab must NOT exist
if [ ! -e "$HOME/goose-lab" ]; then
    pass "Workspace isolation: ~/goose-lab does not exist"
else
    fail "Workspace isolation: ~/goose-lab unexpectedly exists"
fi

# 2. Goose binary exists and is executable
GOOSE_BIN="$(command -v goose 2>/dev/null || true)"
if [ -n "$GOOSE_BIN" ] && [ -x "$GOOSE_BIN" ]; then
    pass "Goose binary exists and is executable"
else
    fail "Goose binary not found on PATH or ~/.local/bin"
fi

# 3. Goose version matches lab/versions.env
if [ -n "$GOOSE_BIN" ]; then
    ACTUAL_GOOSE_VER="$("$GOOSE_BIN" --version 2>/dev/null | tr -d '[:space:]')"
    if [ "$ACTUAL_GOOSE_VER" = "$EXPECTED_GOOSE_CLI_VERSION" ]; then
        pass "Goose CLI version matches pinned version ($ACTUAL_GOOSE_VER)"
    else
        fail "Goose CLI version mismatch: got '$ACTUAL_GOOSE_VER', expected '$EXPECTED_GOOSE_CLI_VERSION'"
    fi
else
    fail "Goose CLI version check skipped (binary missing)"
fi

# 4. Ollama reachable on 127.0.0.1:11434 and qwen3:8b model + digest present
OLLAMA_TAGS_JSON="$(curl -sf --max-time 10 "${EXPECTED_OLLAMA_HOST}/api/tags" 2>/dev/null || true)"
if [ -n "$OLLAMA_TAGS_JSON" ]; then
    pass "Ollama API reachable at ${EXPECTED_OLLAMA_HOST}"
    OLLAMA_CHECK="$(OLLAMA_TAGS_JSON="$OLLAMA_TAGS_JSON" python3 - "$EXPECTED_OLLAMA_MODEL" "$EXPECTED_OLLAMA_DIGEST" <<'PY'
import json, os, sys
target_model, target_digest = sys.argv[1], sys.argv[2]
data = json.loads(os.environ["OLLAMA_TAGS_JSON"])
for m in data.get("models", []):
    if m.get("name") == target_model or m.get("model") == target_model:
        digest = m.get("digest", "")
        if digest == target_digest:
            print("OK_DIGEST")
        else:
            print(f"BAD_DIGEST:{digest}")
        sys.exit(0)
print("MISSING_MODEL")
PY
)"
    if [ "$OLLAMA_CHECK" = "OK_DIGEST" ]; then
        pass "Ollama model ${EXPECTED_OLLAMA_MODEL} present with pinned digest"
    else
        fail "Ollama model check failed (${OLLAMA_CHECK})"
    fi
else
    fail "Ollama API not reachable at ${EXPECTED_OLLAMA_HOST}"
    fail "Ollama model check skipped (API unreachable)"
fi

# 5. Goose config points to local Ollama qwen3:8b with developer extension and no cloud keys
if [ -f "$CONFIG_FILE" ]; then
    CONFIG_CHECK="$(python3 - "$CONFIG_FILE" "$SECRETS_FILE" "$EXPECTED_OLLAMA_HOST" "$EXPECTED_OLLAMA_MODEL" <<'PY'
import os, re, sys

cfg_path, sec_path, exp_host, exp_model = sys.argv[1:5]
with open(cfg_path, "r", encoding="utf-8") as f:
    text = f.read()

errors = []
if not re.search(r"(?m)^active_provider:\s*ollama\s*$", text):
    errors.append("active_provider!=ollama")
if not re.search(r"(?m)^OLLAMA_HOST:\s*" + re.escape(exp_host) + r"\s*$", text):
    errors.append("OLLAMA_HOST mismatch")
if not re.search(r"(?ms)^providers:\s.*?^\s{2}ollama:\s.*?^\s{4}enabled:\s*true\b", text):
    errors.append("providers.ollama.enabled!=true")
if not re.search(r"(?ms)^providers:\s.*?^\s{2}ollama:\s.*?^\s{4}model:\s*" + re.escape(exp_model) + r"\s*$", text):
    errors.append("providers.ollama.model mismatch")
if not re.search(r"(?ms)^\s{2}developer:\s.*?^\s{4}enabled:\s*true\b", text):
    errors.append("extensions.developer.enabled!=true")

cloud_key_pattern = re.compile(
    r"(OPENAI_API_KEY|ANTHROPIC_API_KEY|GOOGLE_API_KEY|GEMINI_API_KEY|OPENROUTER_API_KEY|XAI_API_KEY|AZURE_OPENAI_API_KEY|\bsk-[A-Za-z0-9]{16,}|\bAIza[0-9A-Za-z_-]{20,})"
)
if cloud_key_pattern.search(text):
    errors.append("cloud key pattern found in config.yaml")

if os.path.isfile(sec_path):
    with open(sec_path, "r", encoding="utf-8") as sf:
        sec_text = sf.read()
    if cloud_key_pattern.search(sec_text):
        errors.append("cloud key pattern found in secrets.yaml")

if errors:
    print("FAIL:" + ";".join(errors))
else:
    print("OK")
PY
)"
    if [ "$CONFIG_CHECK" = "OK" ]; then
        pass "Goose config uses local Ollama (${EXPECTED_OLLAMA_MODEL} at ${EXPECTED_OLLAMA_HOST}), developer enabled, no cloud keys"
    else
        fail "Goose config check failed (${CONFIG_CHECK})"
    fi
else
    fail "Goose config file missing (~/.config/goose/config.yaml)"
fi

# 6. Goose-built subnet_auditor.py exists and compiles cleanly
if [ -s "$AUDITOR" ]; then
    if python3 -m py_compile "$AUDITOR" 2>/dev/null; then
        pass "Goose-built subnet_auditor.py exists and compiles cleanly"
    else
        fail "Goose-built subnet_auditor.py failed python3 -m py_compile"
    fi
else
    fail "Goose-built subnet_auditor.py missing or empty in ~/swarm-goose/demo"
fi

# 7. Run auditor against inventory_clean.json (expect exit 0, 0 findings)
CLEAN_FIXTURE="$TESTDATA_DIR/inventory_clean.json"
if [ -s "$AUDITOR" ] && [ -f "$CLEAN_FIXTURE" ]; then
    CLEAN_OUT="$(python3 "$AUDITOR" "$CLEAN_FIXTURE" 2>&1)"
    CLEAN_RC=$?
    if [ "$CLEAN_RC" -eq 0 ]; then
        pass "Auditor exited 0 on inventory_clean.json"
    else
        fail "Auditor exited $CLEAN_RC on inventory_clean.json (expected 0)"
    fi

    if printf '%s\n' "$CLEAN_OUT" | grep -q "Invalid CIDRs: 0" \
        && printf '%s\n' "$CLEAN_OUT" | grep -q "Host bits set CIDRs: 0" \
        && printf '%s\n' "$CLEAN_OUT" | grep -q "Duplicate (site, vlan) pairs: 0" \
        && printf '%s\n' "$CLEAN_OUT" | grep -q "Overlapping CIDRs: 0"; then
        pass "Auditor reported 0 invalid, 0 host-bits, 0 duplicates, 0 overlaps on inventory_clean.json"
    else
        fail "Auditor clean output unexpected: $(printf '%s' "$CLEAN_OUT" | tr '\n' ' ')"
    fi
else
    fail "Clean fixture test skipped (auditor or inventory_clean.json missing)"
fi

# 8. Run auditor against inventory_risky.json (expect non-zero exit, no crash, all defects detected)
RISKY_FIXTURE="$TESTDATA_DIR/inventory_risky.json"
if [ -s "$AUDITOR" ] && [ -f "$RISKY_FIXTURE" ]; then
    RISKY_OUT="$(python3 "$AUDITOR" "$RISKY_FIXTURE" 2>&1)"
    RISKY_RC=$?
    if [ "$RISKY_RC" -ne 0 ] && ! printf '%s\n' "$RISKY_OUT" | grep -q "Traceback"; then
        pass "Auditor exited non-zero ($RISKY_RC) without crashing on inventory_risky.json"
    else
        fail "Auditor risky run failed (rc=$RISKY_RC): $(printf '%s' "$RISKY_OUT" | tr '\n' ' ')"
    fi

    RISKY_CHECK="$(RISKY_OUT="$RISKY_OUT" python3 - <<'PY'
import os, re
out = os.environ["RISKY_OUT"]
missing = []
checks = [
    ("invalid_count", r"Invalid CIDRs:\s*1\b"),
    ("invalid_rsk007", r"rsk-007.*192\.0\.2\.999/24"),
    ("hostbits_count", r"Host bits set CIDRs:\s*1\b"),
    ("hostbits_rsk005", r"rsk-005.*198\.51\.100\.5/25"),
    ("dup_count", r"Duplicate \(site, vlan\) pairs:\s*1\b"),
    ("dup_branch_north_210", r"branch-north.*210"),
    ("overlap_count", r"Overlapping CIDRs:\s*4\b"),
    ("overlap_001_002", r"(rsk-001.*rsk-002|rsk-002.*rsk-001)"),
    ("overlap_003_004", r"(rsk-003.*rsk-004|rsk-004.*rsk-003)"),
    ("overlap_005_006", r"(rsk-005.*rsk-006|rsk-006.*rsk-005)"),
    ("overlap_008_009", r"(rsk-008.*rsk-009|rsk-009.*rsk-008)"),
]
for name, pat in checks:
    if not re.search(pat, out):
        missing.append(name)
if "rsk-010" in out:
    missing.append("false_positive_rsk010")
if missing:
    print("FAIL:" + ",".join(missing))
else:
    print("OK")
PY
)"
    if [ "$RISKY_CHECK" = "OK" ]; then
        pass "Auditor detected invalid CIDR (rsk-007), host-bits CIDR (rsk-005), duplicate VLAN (branch-north/210), and all 4 overlap pairs without flagging rsk-010"
    else
        fail "Auditor risky findings incomplete (${RISKY_CHECK})"
    fi
else
    fail "Risky fixture test skipped (auditor or inventory_risky.json missing)"
fi

# 9. Timing logs exist and are non-empty
TIMING_FILES=(
    "08_goose_build_time.txt"
    "13b_goose_repair_time.txt"
    "20_goose_repair_v4_time.txt"
)
MISSING_TIMINGS=()
for tf in "${TIMING_FILES[@]}"; do
    if [ ! -s "$EVIDENCE_DIR/$tf" ]; then
        MISSING_TIMINGS+=("$tf")
    fi
done
if [ "${#MISSING_TIMINGS[@]}" -eq 0 ]; then
    pass "All ${#TIMING_FILES[@]} Goose wall-clock timing logs exist and are non-empty"
else
    fail "Missing or empty timing logs: ${MISSING_TIMINGS[*]}"
fi

# 10. Raw evidence artifacts exist and are non-empty
EVIDENCE_FILES=(
    "00_versions.log"
    "01_install.log"
    "02_goose_version.log"
    "03_goose_configure.log"
    "03b_config_yaml.log"
    "04_goose_info.log"
    "05_goose_doctor.log"
    "06_smoke_run.log"
    "06b_smoke_nothink.log"
    "08_goose_build.log"
    "10_test_clean_v1.log"
    "11_test_risky_v1.log"
    "13b_goose_repair.log"
    "20_goose_repair_v4.log"
    "22_test_clean_final.log"
    "23_test_risky_final.log"
)
MISSING_EVIDENCE=()
for ef in "${EVIDENCE_FILES[@]}"; do
    if [ ! -s "$EVIDENCE_DIR/$ef" ]; then
        MISSING_EVIDENCE+=("$ef")
    fi
done
if [ "${#MISSING_EVIDENCE[@]}" -eq 0 ]; then
    pass "All ${#EVIDENCE_FILES[@]} required raw evidence logs exist and are non-empty"
else
    fail "Missing or empty raw evidence logs: ${MISSING_EVIDENCE[*]}"
fi

TOTAL_COUNT=$((PASS_COUNT + FAIL_COUNT))
echo "=== Summary: ${PASS_COUNT}/${TOTAL_COUNT} checks passed, ${FAIL_COUNT} failed ==="

if [ "$FAIL_COUNT" -ne 0 ]; then
    exit 1
fi
exit 0
