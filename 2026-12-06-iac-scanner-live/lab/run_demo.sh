#!/usr/bin/env bash
# End-to-end live-lab runner for alphacrack/iac-scanner with local Ollama (qwen3:8b)
# and deterministic Checkov comparison.
#
# Local synthetic Terraform only: no cloud account, no cloud API keys, no terraform apply.
# Usage:
#   ./run_demo.sh [work_dir]
# Defaults to the directory containing this script.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${1:-$SCRIPT_DIR}"
VENV_DIR="$WORK_DIR/.venv"
OUT_DIR="$WORK_DIR/out"
TESTDATA_DIR="$WORK_DIR/testdata"
PATCH_FILE="$WORK_DIR/patches/ollama-reasoning-env.patch"
REQ_FILE="$WORK_DIR/requirements.txt"
COMPARE_PY="$WORK_DIR/compare_results.py"

# Unset any cloud API keys to guarantee 100% local offline LLM execution
unset OPENAI_API_KEY ANTHROPIC_API_KEY GITHUB_TOKEN GH_TOKEN

export OLLAMA_HOST="http://127.0.0.1:11434"
export IAC_PROVIDER="ollama"
export IAC_ANALYSIS_MODEL="qwen3:8b"
export IAC_FIX_MODEL="qwen3:8b"
export IAC_OLLAMA_REASONING="false"
export IAC_NO_CACHE="1"

echo "=== iac-scanner Live-Lab Demo ==="
echo "Work dir : $WORK_DIR"
echo "Provider : $IAC_PROVIDER ($OLLAMA_HOST)"
echo "Model    : $IAC_ANALYSIS_MODEL (IAC_OLLAMA_REASONING=$IAC_OLLAMA_REASONING)"

# 1. Verify local Ollama + qwen3:8b
if ! curl -sf "$OLLAMA_HOST/api/tags" | grep -q '"qwen3:8b"'; then
  echo "ERROR: Local Ollama at $OLLAMA_HOST does not list qwen3:8b." >&2
  exit 1
fi

# 2. Verify synthetic Terraform fixture exists
if [[ ! -f "$TESTDATA_DIR/main.tf" ]]; then
  echo "ERROR: Missing synthetic Terraform fixture at $TESTDATA_DIR/main.tf" >&2
  exit 1
fi

# 3. Create venv and install pinned official release if not already installed
if [[ ! -x "$VENV_DIR/bin/iac-scan" ]]; then
  echo "--- Creating Python virtual environment and installing pinned packages ---"
  python3 -m venv "$VENV_DIR"
  "$VENV_DIR/bin/pip" install --upgrade pip -q
  "$VENV_DIR/bin/pip" install -r "$REQ_FILE"
fi

# 4. Apply minimal opt-in patch for IAC_OLLAMA_REASONING=false (idempotent)
SITE_PACKAGES="$("$VENV_DIR/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
if [[ -f "$PATCH_FILE" ]]; then
  if patch -p1 --reverse --dry-run -s -d "$SITE_PACKAGES" < "$PATCH_FILE" >/dev/null 2>&1; then
    echo "--- Patch already applied: $(basename "$PATCH_FILE") ---"
  else
    echo "--- Applying patch: $(basename "$PATCH_FILE") ---"
    patch -p1 -d "$SITE_PACKAGES" < "$PATCH_FILE"
  fi
fi

# 5. Prepare output directories and record exact versions
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR/01-initial" "$OUT_DIR/02-fixed-copy" "$OUT_DIR/02-rescan" "$OUT_DIR/03-checkov"

{
  echo "python=$(python3 --version 2>&1)"
  echo "ollama=$(curl -sf "$OLLAMA_HOST/api/version")"
  echo "iac_scan=$("$VENV_DIR/bin/iac-scan" --version 2>&1)"
  echo "checkov=$("$VENV_DIR/bin/checkov" --version 2>&1)"
  echo "--- pinned key packages ---"
  "$VENV_DIR/bin/pip" freeze | grep -E '^(iac-scanner|langchain-ollama|langchain|langchain-core|ollama|checkov|pydantic|click|tiktoken)==' | sort
} | tee "$OUT_DIR/versions.txt"

"$VENV_DIR/bin/pip" freeze > "$OUT_DIR/pip-freeze.txt"

now_s() {
  python3 -c 'import time; print(f"{time.monotonic():.2f}")'
}

diff_s() {
  python3 -c "print(f'{float($2) - float($1):.2f}')"
}

# 6. Step 1: Initial LLM scan + AI fix generation on risky Terraform fixture
echo ""
echo "--- Step 1: iac-scan initial scan + fix (local qwen3:8b, reasoning=false) ---"
T0="$(now_s)"
"$VENV_DIR/bin/iac-scan" scan "$TESTDATA_DIR" \
  --provider ollama \
  --format both \
  --no-cache \
  -o "$OUT_DIR/01-initial" 2>&1 | tee "$OUT_DIR/01-initial/cli.log"
T1="$(now_s)"
T_INITIAL="$(diff_s "$T0" "$T1")"
echo "Step 1 elapsed: ${T_INITIAL}s"

if [[ ! -f "$OUT_DIR/01-initial/fixed/main.tf" ]]; then
  echo "ERROR: Expected AI-generated fix at $OUT_DIR/01-initial/fixed/main.tf" >&2
  exit 1
fi

# 7. Step 2: Apply AI-generated fix to a copy and re-scan with iac-scan (--no-fix)
echo ""
echo "--- Step 2: Apply AI fix to copy and re-scan with iac-scan (local qwen3:8b) ---"
cp "$OUT_DIR/01-initial/fixed/main.tf" "$OUT_DIR/02-fixed-copy/main.tf"
diff -u "$TESTDATA_DIR/main.tf" "$OUT_DIR/02-fixed-copy/main.tf" > "$OUT_DIR/02-fixed-copy/changes.diff" || true

T2="$(now_s)"
"$VENV_DIR/bin/iac-scan" scan "$OUT_DIR/02-fixed-copy" \
  --provider ollama \
  --no-fix \
  --format both \
  --no-cache \
  -o "$OUT_DIR/02-rescan" 2>&1 | tee "$OUT_DIR/02-rescan/cli.log"
T3="$(now_s)"
T_RESCAN="$(diff_s "$T2" "$T3")"
echo "Step 2 elapsed: ${T_RESCAN}s"

# 8. Step 3: Deterministic scanner comparison (Checkov on risky vs fixed copy)
echo ""
echo "--- Step 3: Checkov deterministic scan (risky vs fixed copy) ---"
T4="$(now_s)"
"$VENV_DIR/bin/checkov" -d "$TESTDATA_DIR" --framework terraform -o json --quiet --soft-fail \
  > "$OUT_DIR/03-checkov/risky-checkov.json"
T5="$(now_s)"
T_CKV_RISKY="$(diff_s "$T4" "$T5")"
"$VENV_DIR/bin/checkov" -d "$TESTDATA_DIR" --framework terraform --compact --quiet --soft-fail \
  > "$OUT_DIR/03-checkov/risky-checkov.txt" || true
echo "Checkov risky elapsed: ${T_CKV_RISKY}s"

T6="$(now_s)"
"$VENV_DIR/bin/checkov" -d "$OUT_DIR/02-fixed-copy" --framework terraform -o json --quiet --soft-fail \
  > "$OUT_DIR/03-checkov/fixed-checkov.json"
T7="$(now_s)"
T_CKV_FIXED="$(diff_s "$T6" "$T7")"
"$VENV_DIR/bin/checkov" -d "$OUT_DIR/02-fixed-copy" --framework terraform --compact --quiet --soft-fail \
  > "$OUT_DIR/03-checkov/fixed-checkov.txt" || true
echo "Checkov fixed elapsed: ${T_CKV_FIXED}s"

# 9. Record timings JSON and run side-by-side comparison
cat > "$OUT_DIR/timings.json" <<EOF
{
  "llm_initial_scan_and_fix_s": $T_INITIAL,
  "llm_rescan_fixed_s": $T_RESCAN,
  "checkov_risky_s": $T_CKV_RISKY,
  "checkov_fixed_s": $T_CKV_FIXED
}
EOF

echo ""
"$VENV_DIR/bin/python" "$COMPARE_PY" "$OUT_DIR"
echo ""
echo "=== Done. Outputs written to $OUT_DIR ==="
