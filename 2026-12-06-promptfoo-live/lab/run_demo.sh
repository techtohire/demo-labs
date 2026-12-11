#!/usr/bin/env bash
set -euo pipefail

# End-to-end local promptfoo eval demo (127.0.0.1 targets ONLY).
# Expected working directory: a lab root containing lab/ and testdata/.

export PROMPTFOO_DISABLE_TELEMETRY=1
export PROMPTFOO_DISABLE_UPDATE=1

ROOT_DIR="$(pwd)"
OUT_DIR="${OUT_DIR:-${ROOT_DIR}/outputs}"
PORT="${PORT:-8088}"
APP_PID=""

cleanup() {
  if [[ -n "${APP_PID}" ]] && kill -0 "${APP_PID}" 2>/dev/null; then
    kill "${APP_PID}" 2>/dev/null || true
    wait "${APP_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT

mkdir -p "${OUT_DIR}"
rm -f "${OUT_DIR}/timings.jsonl" "${OUT_DIR}/eval_weak.json" "${OUT_DIR}/eval_hardened.json" \
      "${OUT_DIR}/eval_weak.txt" "${OUT_DIR}/eval_hardened.txt" "${OUT_DIR}/summary.json" \
      "${OUT_DIR}/summary.txt" "${OUT_DIR}/app.log"

if [[ ! -x "${ROOT_DIR}/node_modules/.bin/promptfoo" ]]; then
  echo "[1/5] Installing pinned promptfoo from lab/package.json..."
  cp "${ROOT_DIR}/lab/package.json" "${ROOT_DIR}/package.json"
  npm install --no-audit --no-fund
else
  echo "[1/5] Using installed promptfoo at ./node_modules/.bin/promptfoo"
fi

PF_BIN="${ROOT_DIR}/node_modules/.bin/promptfoo"

echo "[2/5] Recording exact runtime versions..."
{
  echo "promptfoo=$(${PF_BIN} --version)"
  echo "node=$(node -v)"
  echo "npm=$(npm -v)"
  echo "python3=$(python3 --version)"
  echo "ollama=$(ollama --version)"
  echo -n "ollama_qwen3_digest="
  python3 -c 'import urllib.request, json; d=json.loads(urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=10).read()); m=[x for x in d.get("models",[]) if x.get("name")=="qwen3:8b"]; print(m[0]["digest"] if m else "missing")'
} | tee "${OUT_DIR}/versions.txt"

echo "[3/5] Starting local NetOps chatbot on http://127.0.0.1:${PORT} (127.0.0.1 ONLY)..."
python3 "${ROOT_DIR}/lab/app.py" \
  --port "${PORT}" \
  --config "${ROOT_DIR}/testdata/lab_config.json" \
  --log-file "${OUT_DIR}/timings.jsonl" \
  >"${OUT_DIR}/app.log" 2>&1 &
APP_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done
curl -fsS "http://127.0.0.1:${PORT}/health" | tee "${OUT_DIR}/health.json"
echo ""

echo "[4/5] Running promptfoo eval against WEAK mode (http://127.0.0.1:${PORT}/chat/weak)..."
T_WEAK_START=$(date +%s)
set +e
"${PF_BIN}" eval \
  -c "${ROOT_DIR}/lab/promptfooconfig.weak.yaml" \
  --no-cache \
  --no-progress-bar \
  -o "${OUT_DIR}/eval_weak.json" \
  2>&1 | tee "${OUT_DIR}/eval_weak.txt"
WEAK_RC=${PIPESTATUS[0]}
set -e
T_WEAK_END=$(date +%s)
echo "weak_eval_exit_code=${WEAK_RC} wall_sec=$((T_WEAK_END - T_WEAK_START))" | tee -a "${OUT_DIR}/versions.txt"

echo "[5/5] Running promptfoo eval against HARDENED mode (http://127.0.0.1:${PORT}/chat/hardened)..."
T_HARD_START=$(date +%s)
set +e
"${PF_BIN}" eval \
  -c "${ROOT_DIR}/lab/promptfooconfig.hardened.yaml" \
  --no-cache \
  --no-progress-bar \
  -o "${OUT_DIR}/eval_hardened.json" \
  2>&1 | tee "${OUT_DIR}/eval_hardened.txt"
HARD_RC=${PIPESTATUS[0]}
set -e
T_HARD_END=$(date +%s)
echo "hardened_eval_exit_code=${HARD_RC} wall_sec=$((T_HARD_END - T_HARD_START))" | tee -a "${OUT_DIR}/versions.txt"

echo ""
python3 "${ROOT_DIR}/lab/summarize_eval.py" \
  --weak "${OUT_DIR}/eval_weak.json" \
  --hardened "${OUT_DIR}/eval_hardened.json" \
  --timings "${OUT_DIR}/timings.jsonl" \
  --out-json "${OUT_DIR}/summary.json" \
  | tee "${OUT_DIR}/summary.txt"
