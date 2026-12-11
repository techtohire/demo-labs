#!/usr/bin/env bash
# End-to-end Stagehand NetOps Firewall Audit demo runner (127.0.0.1 lab target only).
# Run from the repository / lab root directory (uses relative paths only).

set -euo pipefail

PORT="${FW_GUI_PORT:-18080}"
BASE_URL="http://127.0.0.1:${PORT}"
OLLAMA_URL="${OLLAMA_URL:-http://127.0.0.1:11434}"
OLLAMA_MODEL="${OLLAMA_MODEL:-qwen3:8b}"
OUT_DIR="out"
SERVER_PID=""

cleanup() {
  if [[ -n "${SERVER_PID}" ]] && kill -0 "${SERVER_PID}" 2>/dev/null; then
    kill "${SERVER_PID}" 2>/dev/null || true
    wait "${SERVER_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if [[ ! -f "lab/fw_gui_server.py" || ! -f "lab/stagehand_audit.py" ]]; then
  echo "ERROR: Run this script from the lab root directory containing lab/." >&2
  exit 1
fi

mkdir -p "${OUT_DIR}"

if [[ ! -x ".venv/bin/python" ]]; then
  echo "[demo] Creating Python virtual environment and installing pinned Stagehand dependencies..."
  python3 -m venv .venv
  .venv/bin/pip install --quiet --upgrade pip
  .venv/bin/pip install --quiet -r lab/requirements.txt
fi

echo "[demo] Checking local Ollama (${OLLAMA_URL}) for model ${OLLAMA_MODEL}..."
if ! curl -fsS "${OLLAMA_URL}/api/tags" | grep -q "\"${OLLAMA_MODEL}\""; then
  echo "ERROR: Model ${OLLAMA_MODEL} not found on ${OLLAMA_URL}." >&2
  exit 1
fi

echo "[demo] Starting synthetic firewall admin GUI on ${BASE_URL} (127.0.0.1 only)..."
.venv/bin/python lab/fw_gui_server.py --port "${PORT}" --fixtures-dir lab/fixtures \
  >"${OUT_DIR}/fw_gui_server.log" 2>&1 &
SERVER_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "${BASE_URL}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.2
done

if ! curl -fsS "${BASE_URL}/health" >/dev/null 2>&1; then
  echo "ERROR: Synthetic firewall GUI failed to start on ${BASE_URL}." >&2
  cat "${OUT_DIR}/fw_gui_server.log" >&2 || true
  exit 1
fi
echo "[demo] Synthetic firewall GUI healthy at ${BASE_URL}/health"

echo "[demo] Running Stagehand + Ollama (${OLLAMA_MODEL}) NetOps audit..."
FW_BASE_URL="${BASE_URL}" OLLAMA_URL="${OLLAMA_URL}" OLLAMA_MODEL="${OLLAMA_MODEL}" \
  .venv/bin/python lab/stagehand_audit.py \
  --base-url "${BASE_URL}" \
  --fixtures-dir lab/fixtures \
  --out-dir "${OUT_DIR}"

echo "[demo] Verifying exact CSV parity against fixtures..."
diff -u lab/fixtures/expected_nat.csv "${OUT_DIR}/nat_rules.csv"
diff -u lab/fixtures/expected_firewall.csv "${OUT_DIR}/firewall_rules.csv"

echo "[demo] PASS: Exact 100% CSV match for NAT and Firewall rule tables."
echo "[demo] Outputs written to ${OUT_DIR}/ (nat_rules.csv, firewall_rules.csv, ollama_audit.jsonl, run_summary.json, versions.txt)"
