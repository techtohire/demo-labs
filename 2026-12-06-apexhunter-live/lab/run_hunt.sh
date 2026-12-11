#!/usr/bin/env bash
set -euo pipefail

LAB_ROOT="${LAB_ROOT:-$HOME/swarm-apexhunter}"
VENV_DIR="${VENV_DIR:-$LAB_ROOT/venv}"
DATA_DIR="${DATA_DIR:-$LAB_ROOT/data}"
INTEL_DIR="${INTEL_DIR:-$LAB_ROOT/intel}"
PLAYBOOK_DIR="${PLAYBOOK_DIR:-$LAB_ROOT/playbooks}"
EVIDENCE_DIR="${EVIDENCE_DIR:-$LAB_ROOT/evidence}"
GENERATOR="${GENERATOR:-$LAB_ROOT/generate_logs.py}"
OLLAMA_MODEL="${OLLAMA_MODEL:-qwen3:8b}"
OLLAMA_HOST="${OLLAMA_HOST:-http://127.0.0.1:11434}"
SEED="${SEED:-20260415}"

export OLLAMA_HOST
export PYTHONUNBUFFERED=1

mkdir -p "$DATA_DIR" "$EVIDENCE_DIR"

if [[ ! -x "$VENV_DIR/bin/apexhunter" ]]; then
  echo "ERROR: apexhunter binary not found at $VENV_DIR/bin/apexhunter" >&2
  exit 1
fi

if [[ ! -f "$GENERATOR" ]]; then
  echo "ERROR: generate_logs.py not found at $GENERATOR" >&2
  exit 1
fi

if [[ ! -f "$INTEL_DIR/c2_indicators.csv" ]]; then
  echo "ERROR: Threat intel file not found at $INTEL_DIR/c2_indicators.csv" >&2
  exit 1
fi

echo "[1/4] Checking local Ollama service ($OLLAMA_HOST) for model $OLLAMA_MODEL..."
if ! curl -sf "$OLLAMA_HOST/api/tags" | grep -q "\"$OLLAMA_MODEL\""; then
  echo "ERROR: Ollama model $OLLAMA_MODEL not found at $OLLAMA_HOST" >&2
  exit 1
fi

echo "[2/4] Generating synthetic clean and incident datasets (seed=$SEED)..."
"$VENV_DIR/bin/python" "$GENERATOR" --out-dir "$DATA_DIR" --seed "$SEED"

cd "$LAB_ROOT"

echo "[3/4] Running Beacon-to-Breach playbook against incident dataset..."
T0=$(date +%s)
set +e
"$VENV_DIR/bin/apexhunter" run \
  --playbook "$PLAYBOOK_DIR/beacon_to_breach.yaml" \
  --data-dir "$DATA_DIR/incident" \
  --model "$OLLAMA_MODEL" \
  --export "$EVIDENCE_DIR/beacon_to_breach.json" \
  --markdown "$EVIDENCE_DIR/beacon_to_breach.md" \
  > "$EVIDENCE_DIR/beacon_to_breach.log" 2>&1
RC_INCIDENT=$?
set -e
T1=$(date +%s)
ELAPSED_INCIDENT=$((T1 - T0))
echo "  -> beacon_to_breach exit=$RC_INCIDENT wall_time=${ELAPSED_INCIDENT}s"
if [[ "$RC_INCIDENT" -ne 0 ]]; then
  cat "$EVIDENCE_DIR/beacon_to_breach.log" >&2
  exit "$RC_INCIDENT"
fi

echo "[4/4] Running Clean-Baseline playbook against clean dataset..."
T2=$(date +%s)
set +e
"$VENV_DIR/bin/apexhunter" run \
  --playbook "$PLAYBOOK_DIR/clean_baseline.yaml" \
  --data-dir "$DATA_DIR/clean" \
  --model "$OLLAMA_MODEL" \
  --export "$EVIDENCE_DIR/clean_baseline.json" \
  --markdown "$EVIDENCE_DIR/clean_baseline.md" \
  > "$EVIDENCE_DIR/clean_baseline.log" 2>&1
RC_CLEAN=$?
set -e
T3=$(date +%s)
ELAPSED_CLEAN=$((T3 - T2))
echo "  -> clean_baseline exit=$RC_CLEAN wall_time=${ELAPSED_CLEAN}s"
if [[ "$RC_CLEAN" -ne 0 ]]; then
  cat "$EVIDENCE_DIR/clean_baseline.log" >&2
  exit "$RC_CLEAN"
fi

echo "Done. Evidence files written to $EVIDENCE_DIR:"
ls -lh "$EVIDENCE_DIR"
