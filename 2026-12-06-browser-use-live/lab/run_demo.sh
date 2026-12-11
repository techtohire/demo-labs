#!/usr/bin/env bash
# End-to-end live-lab demo script for Browser Use + local Ollama qwen3:8b
# Runs strictly against 127.0.0.1 inside the Ubuntu 24.04 lab vee em.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
OUT_DIR="${OUT_DIR:-${ROOT_DIR}/out}"
PORT="${ROUTER_PORT:-8088}"
TARGET_URL="http://127.0.0.1:${PORT}"
KEEP_SERVER=0

for arg in "$@"; do
  case "$arg" in
    --keep-server) KEEP_SERVER=1 ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

mkdir -p "${OUT_DIR}"

echo "[1/7] Checking Python venv and installing pinned dependencies..."
if [ ! -x "${ROOT_DIR}/.venv/bin/python" ]; then
  if ! python3 -m venv "${ROOT_DIR}/.venv" 2>/dev/null; then
    echo "Installing python3.12-venv via apt..."
    sudo apt-get update -qq && sudo apt-get install -y -qq python3.12-venv
    rm -rf "${ROOT_DIR}/.venv"
    python3 -m venv "${ROOT_DIR}/.venv"
  fi
fi

"${ROOT_DIR}/.venv/bin/pip" install -q --upgrade pip
"${ROOT_DIR}/.venv/bin/pip" install -q -r "${SCRIPT_DIR}/requirements.txt"

if ! ls -d "${HOME}/.cache/ms-playwright/chromium-"* >/dev/null 2>&1; then
  echo "[1/7] Installing Playwright Chromium..."
  "${ROOT_DIR}/.venv/bin/playwright" install chromium
fi

echo "[2/7] Recording exact versions..."
{
  echo "python=$(python3 --version)"
  echo "venv_python=$("${ROOT_DIR}/.venv/bin/python" --version)"
  echo "ollama=$(ollama --version 2>&1 | head -n 1)"
  echo "ollama_model=$(ollama list | awk '$1 ~ /^qwen3:8b/ {print $1, $2, $3, $4}')"
  echo "firefox=$(firefox --version 2>/dev/null || echo 'not-found')"
  CHROME_BIN="$("${ROOT_DIR}/.venv/bin/python" -c 'from browser_use.browser.local import find_binary; print(find_binary())')"
  echo "chromium=$("${CHROME_BIN}" --version 2>/dev/null || echo 'unknown')"
  "${ROOT_DIR}/.venv/bin/pip" show browser-use playwright browser-harness pydantic-ai-slim httpx | grep -E '^(Name|Version):'
} > "${OUT_DIR}/versions.txt"
cat "${OUT_DIR}/versions.txt"

echo "[3/7] Starting synthetic NetOps router console on ${TARGET_URL}..."
export ROUTER_ADMIN_PASSWORD="$("${ROOT_DIR}/.venv/bin/python" -c 'import secrets; print(secrets.token_urlsafe(18))')"
export ANONYMIZED_TELEMETRY=false

"${ROOT_DIR}/.venv/bin/python" "${SCRIPT_DIR}/router_app.py" --port "${PORT}" > "${OUT_DIR}/router_app.log" 2>&1 &
ROUTER_PID=$!

cleanup() {
  if [ "${KEEP_SERVER}" -eq 0 ] && kill -0 "${ROUTER_PID}" 2>/dev/null; then
    kill "${ROUTER_PID}" 2>/dev/null || true
    wait "${ROUTER_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT

for _ in $(seq 1 30); do
  if curl -sf "${TARGET_URL}/api/health" > "${OUT_DIR}/health.json"; then
    break
  fi
  sleep 0.3
done
cat "${OUT_DIR}/health.json"
echo ""

echo "[4/7] Capturing BEFORE state from router API..."
curl -sf "${TARGET_URL}/api/rules" > "${OUT_DIR}/rules_before.json"
curl -sf "${TARGET_URL}/api/audit" > "${OUT_DIR}/audit_before.json"

echo "[5/7] Running Browser Use agent with local Ollama qwen3:8b..."
"${ROOT_DIR}/.venv/bin/python" "${SCRIPT_DIR}/run_agent.py" \
  --target-url "${TARGET_URL}" \
  --max-steps 8 \
  --metrics-out "${OUT_DIR}/agent_metrics.json" \
  2>&1 | tee "${OUT_DIR}/agent_run.log"

echo "[6/7] Capturing AFTER state from router API..."
curl -sf "${TARGET_URL}/api/rules" > "${OUT_DIR}/rules_after.json"
curl -sf "${TARGET_URL}/api/audit" > "${OUT_DIR}/audit_after.json"

echo "[7/7] Verifying GUI rendering in Firefox..."
curl -sf "${TARGET_URL}/status" > "${OUT_DIR}/status_page.html"
if command -v firefox >/dev/null 2>&1; then
  FF_PROFILE="${OUT_DIR}/.ff-profile"
  rm -rf "${FF_PROFILE}" && mkdir -p "${FF_PROFILE}"
  if timeout 30 firefox --headless -profile "${FF_PROFILE}" --window-size=1280,900 \
      --screenshot "${OUT_DIR}/firefox_status.png" "${TARGET_URL}/status" \
      > "${OUT_DIR}/firefox_check.log" 2>&1; then
    echo "Firefox headless screenshot saved to out/firefox_status.png"
  else
    echo "Firefox headless screenshot skipped or timed out; HTML verified via curl." | tee -a "${OUT_DIR}/firefox_check.log"
  fi
  rm -rf "${FF_PROFILE}"
fi

echo ""
echo "Demo complete. Outputs saved in ${OUT_DIR}"
if [ "${KEEP_SERVER}" -eq 1 ]; then
  echo "Router console left running on ${TARGET_URL} (PID ${ROUTER_PID})."
  echo "Open in Firefox desktop: firefox ${TARGET_URL}/status &"
fi
