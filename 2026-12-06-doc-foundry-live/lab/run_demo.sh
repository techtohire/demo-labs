#!/usr/bin/env bash
set -euo pipefail

# End-to-end DOC-foundry live-lab runner (local Ollama qwen3:8b, defensive synthetic logs only).
# Usage: bash lab/run_demo.sh [WORK_DIR]
# Defaults to ~/swarm-doc so ~/doc-lab stays clean for on-camera recording.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${1:-$HOME/swarm-doc}"
APP_DIR="$WORK_DIR/app"
VENV_DIR="$WORK_DIR/venv"
OUT_DIR="$WORK_DIR/out"
FIXTURES_DIR="$SCRIPT_DIR/fixtures"
PATCH_FILE="$SCRIPT_DIR/patches/ollama-provider.patch"
LOCK_FILE="$SCRIPT_DIR/requirements.lock"
UPSTREAM_REPO="https://github.com/mjha-arya/DOC-foundry.git"
UPSTREAM_COMMIT="35c79340005484daf7511f12aa6ff29a65364d72"

mkdir -p "$WORK_DIR" "$OUT_DIR"

echo "=== [1/6] Preflight: local Ollama 127.0.0.1:11434 + qwen3:8b ==="
curl -sf http://127.0.0.1:11434/api/tags | grep -q '"qwen3:8b"' || {
  echo "ERROR: Ollama model qwen3:8b not available at http://127.0.0.1:11434" >&2
  exit 1
}
echo "Ollama 127.0.0.1:11434 reachable with qwen3:8b."

echo "=== [2/6] Install pinned upstream DOC-foundry ($UPSTREAM_COMMIT) + patch ==="
rm -rf "$APP_DIR"
git clone -q "$UPSTREAM_REPO" "$APP_DIR"
git -C "$APP_DIR" checkout -q "$UPSTREAM_COMMIT"
git -C "$APP_DIR" apply "$PATCH_FILE"
echo "Cloned DOC-foundry at $(git -C "$APP_DIR" rev-parse --short HEAD) and applied ollama-provider.patch."

echo "=== [3/6] Create Python 3.12 virtualenv & install pinned dependencies ==="
if [ ! -x "$VENV_DIR/bin/python" ]; then
  python3 -m venv "$VENV_DIR"
fi
"$VENV_DIR/bin/pip" install -q --upgrade pip
"$VENV_DIR/bin/pip" install -q -r "$LOCK_FILE"

{
  echo "upstream_repo=$UPSTREAM_REPO"
  echo "upstream_commit=$UPSTREAM_COMMIT"
  echo "python=$(python3 --version)"
  echo "ollama=$(ollama --version 2>&1)"
  echo "ollama_model=qwen3:8b"
  echo "ollama_host=http://127.0.0.1:11434"
  echo "ollama_think=false"
  "$VENV_DIR/bin/pip" freeze | grep -iE '^(langgraph|pydantic|PyYAML|fastmcp|anthropic)=='
} > "$OUT_DIR/versions.txt"
cat "$OUT_DIR/versions.txt"

echo "=== [4/6] Run live Blue-vs-Red self-repair loop on local qwen3:8b ==="
rm -f "$OUT_DIR/prompts.jsonl" "$OUT_DIR/demo_run.log"
T_START=$(date +%s)
(
  cd "$APP_DIR"
  export OLLAMA_HOST="http://127.0.0.1:11434"
  export OLLAMA_MODEL="qwen3:8b"
  export OLLAMA_THINK="0"
  export FOUNDRY_NO_CACHE="1"
  export FOUNDRY_PROMPT_LOG="$OUT_DIR/prompts.jsonl"
  export FOUNDRY_CORPUS_FILE="$FIXTURES_DIR/synthetic_events.json"
  export FOUNDRY_SEED_RULE="$FIXTURES_DIR/initial_brittle_rule.yml"
  THREAT_TEXT="$(cat "$FIXTURES_DIR/certutil_t1105_threat.txt")"
  "$VENV_DIR/bin/python" src/run.py --ollama --max-rounds 3 "$THREAT_TEXT"
) | tee "$OUT_DIR/demo_run.log"
T_END=$(date +%s)
echo "Total live Blue-vs-Red pipeline elapsed: $((T_END - T_START))s"

BUNDLE_DIR="$(ls -dt "$APP_DIR/Outputs/"* 2>/dev/null | head -n 1)"
if [ -z "$BUNDLE_DIR" ] || [ ! -d "$BUNDLE_DIR" ]; then
  echo "ERROR: Could not locate generated proof bundle directory." >&2
  exit 1
fi
echo "$BUNDLE_DIR" > "$OUT_DIR/bundle_dir.txt"

echo "=== [5/6] Verify brittle-vs-hardened rules & Kartikeya deployment approval gate ==="
"$VENV_DIR/bin/python" "$SCRIPT_DIR/verify_gate.py" \
  --app-dir "$APP_DIR" \
  --bundle-dir "$BUNDLE_DIR" \
  --brittle-rule "$FIXTURES_DIR/initial_brittle_rule.yml" \
  --events "$FIXTURES_DIR/synthetic_events.json" \
  --approver "soc-lead" | tee "$OUT_DIR/approval_gate.log"

cp "$FIXTURES_DIR/initial_brittle_rule.yml" "$OUT_DIR/initial_brittle_rule.yml"
cp "$BUNDLE_DIR/rule.yml" "$OUT_DIR/hardened_rule.yml"
cp "$BUNDLE_DIR/proof.json" "$OUT_DIR/proof.json"
cp "$BUNDLE_DIR/report.md" "$OUT_DIR/report.md"
cp "$BUNDLE_DIR/deploy-record.json" "$OUT_DIR/deploy-record.json"
diff -u "$OUT_DIR/initial_brittle_rule.yml" "$OUT_DIR/hardened_rule.yml" > "$OUT_DIR/rule.diff" || true

"$VENV_DIR/bin/python" - "$OUT_DIR/prompts.jsonl" "$OUT_DIR/timings.json" "$((T_END - T_START))" <<'PY'
import json, sys
from pathlib import Path

prompts_path, out_path, wall_s = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3])
calls = []
for line in prompts_path.read_text(encoding="utf-8").splitlines():
    if not line.strip():
        continue
    d = json.loads(line)
    calls.append({
        "tag": d["tag"],
        "model": d["model"],
        "think": d["think"],
        "elapsed_s": d["elapsed_s"],
        "chars": d["chars"],
        "cached": d["cached"],
    })
summary = {
    "model": "qwen3:8b",
    "ollama_host": "http://127.0.0.1:11434",
    "think": False,
    "calls": calls,
    "llm_total_s": round(sum(c["elapsed_s"] for c in calls), 3),
    "pipeline_wall_s": wall_s,
}
out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
print(json.dumps(summary, indent=2))
PY

echo "=== [6/6] Run upstream deterministic eval suite ==="
(
  cd "$APP_DIR"
  "$VENV_DIR/bin/python" src/run.py --evals
) 2>&1 | tee "$OUT_DIR/evals.log"

echo "=== DEMO COMPLETE — artifacts in $OUT_DIR ==="
