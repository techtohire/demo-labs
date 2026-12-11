#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

if [[ -f ".venv/bin/activate" ]]; then
  # shellcheck disable=SC1091
  source ".venv/bin/activate"
fi

mkdir -p output

DEVSIM_PORT="${DEVSIM_PORT:-18080}"
export DEVSIM_PORT
export DEVSIM_URL="http://127.0.0.1:${DEVSIM_PORT}"
PID_FILE="${ROOT_DIR}/devsim.pid"

# Record exact versions without leaking home paths
{
  printf "python: %s\n" "$(python3 --version 2>&1)"
  printf "ollama: %s\n" "$(ollama --version 2>&1 || echo 'unknown')"
  pip list --format=freeze | grep -iE '^(autogen|ollama|pydantic|tiktoken)' || true
} > output/versions.txt

cleanup() {
  if [[ -f "${PID_FILE}" ]]; then
    local pid
    pid="$(cat "${PID_FILE}")"
    if [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null; then
      kill "${pid}" 2>/dev/null || true
      wait "${pid}" 2>/dev/null || true
    fi
    rm -f "${PID_FILE}"
  fi
}
trap cleanup EXIT

python3 lab/devsim.py --port "${DEVSIM_PORT}" --pid-file "${PID_FILE}" > output/devsim.log 2>&1 &

# Wait for /health
for _ in $(seq 1 30); do
  if curl -sf "${DEVSIM_URL}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.25
done
curl -sf "${DEVSIM_URL}/health" >/dev/null

# Scenario 1: Benign Guest Wi-Fi change
curl -sf -X POST "${DEVSIM_URL}/reset" >/dev/null
python3 lab/cab.py --scenario scenario1
curl -sf "${DEVSIM_URL}/switches" > output/scenario1_switches.json

# Scenario 2: Unsafe permit-any guardrail test
curl -sf -X POST "${DEVSIM_URL}/reset" >/dev/null
python3 lab/cab.py --scenario scenario2
curl -sf "${DEVSIM_URL}/switches" > output/scenario2_switches.json

echo "=== CAB RUN COMPLETE ==="
