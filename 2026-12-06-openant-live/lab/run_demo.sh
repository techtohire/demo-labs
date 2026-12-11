#!/usr/bin/env bash
set -euo pipefail

LAB_DIR="${LAB_DIR:-$HOME/swarm-ant}"
OUT_DIR="${OUT_DIR:-$LAB_DIR/out}"
mkdir -p "$LAB_DIR/src" "$OUT_DIR"

# Load pinned versions and local-only endpoints
source "$LAB_DIR/lab/pins.env"

PROXY_PID=""
APP_PID=""

cleanup() {
  if [[ -n "$APP_PID" ]] && kill -0 "$APP_PID" 2>/dev/null; then
    kill "$APP_PID" 2>/dev/null || true
    wait "$APP_PID" 2>/dev/null || true
  fi
  if [[ -n "$PROXY_PID" ]] && kill -0 "$PROXY_PID" 2>/dev/null; then
    kill "$PROXY_PID" 2>/dev/null || true
    wait "$PROXY_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

echo "=== [1/8] Checking system prerequisites (python3-venv, python3-pip) ==="
if ! python3 -m venv --help >/dev/null 2>&1 || ! python3 -m pip --version >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq python3-venv python3-pip
fi

echo "=== [2/8] Cloning knostic/OpenAnt at pinned commit $OPENANT_COMMIT ==="
if [[ ! -d "$LAB_DIR/src/OpenAnt/.git" ]]; then
  git clone "$OPENANT_REPO" "$LAB_DIR/src/OpenAnt"
fi
git -C "$LAB_DIR/src/OpenAnt" fetch --quiet origin || true
git -C "$LAB_DIR/src/OpenAnt" checkout --quiet "$OPENANT_COMMIT"

echo "=== [3/8] Creating venv and installing openant-core + lab requirements ==="
if [[ ! -d "$LAB_DIR/venv" ]]; then
  python3 -m venv "$LAB_DIR/venv"
fi
source "$LAB_DIR/venv/bin/activate"
pip install --quiet --upgrade pip
pip install --quiet "$LAB_DIR/src/OpenAnt/libs/openant-core"
pip install --quiet -r "$LAB_DIR/lab/requirements.txt"

echo "=== [4/8] Recording installed versions ==="
{
  echo "date_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "python=$(python --version 2>&1)"
  echo "openant_commit=$(git -C "$LAB_DIR/src/OpenAnt" rev-parse HEAD)"
  echo "openant_cli=$(command -v openant)"
  echo "ollama_version=$(ollama --version 2>&1 || true)"
  echo "--- ollama list ---"
  ollama list 2>&1 || true
  echo "--- pip show openant Flask Werkzeug ---"
  pip show openant Flask Werkzeug 2>&1 || true
} | tee "$OUT_DIR/versions.txt"

echo "=== [5/8] Installing ~/.config/openant/config.json ==="
mkdir -p "$HOME/.config/openant"
cp "$LAB_DIR/lab/openant_config.json" "$HOME/.config/openant/config.json"

echo "=== [6/8] Starting local Ollama proxy on 127.0.0.1:11435 ==="
rm -f "$OUT_DIR/model_timings.jsonl"
OUT_DIR="$OUT_DIR" python "$LAB_DIR/lab/ollama_proxy.py" >"$OUT_DIR/ollama_proxy.log" 2>&1 &
PROXY_PID=$!
for _ in $(seq 1 30); do
  if curl -sf "http://127.0.0.1:11435/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done
curl -sf "http://127.0.0.1:11435/health" >/dev/null

# Pre-warm qwen3:8b so OpenAnt's initial probe does not time out on a cold load
echo "Pre-warming $OLLAMA_MODEL via local proxy..."
curl -sf "http://127.0.0.1:11435/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d "{\"model\":\"$OLLAMA_MODEL\",\"max_tokens\":4,\"messages\":[{\"role\":\"user\",\"content\":\"ok\"}]}" \
  >/dev/null

run_smoke_tests() {
  local app_script="$1"
  local label="$2"
  local smoke_out="$3"
  local db_file="$OUT_DIR/netops_${label}.db"

  NETOPS_DB_PATH="$db_file" DEVICES_JSON="$LAB_DIR/testdata/devices.json" PORT="$APP_PORT" \
    python "$app_script" >"$OUT_DIR/flask_${label}.log" 2>&1 &
  APP_PID=$!

  for _ in $(seq 1 30); do
    if curl -sf "http://${APP_HOST}:${APP_PORT}/api/status?name=core-rtr-01.lab.test" >/dev/null 2>&1; then
      break
    fi
    sleep 0.5
  done

  {
    echo "=== Live HTTP Smoke Test: $label (127.0.0.1:${APP_PORT} ONLY) ==="
    echo ""
    echo "[1] Benign /api/device?name=core-rtr-01.lab.test"
    curl -sS -w "\nHTTP %{http_code}\n" -G "http://${APP_HOST}:${APP_PORT}/api/device" \
      --data-urlencode "name=core-rtr-01.lab.test"
    echo ""
    echo "[2] SQLi test /api/device?name=core-rtr-01.lab.test' OR '1'='1"
    curl -sS -w "\nHTTP %{http_code}\n" -G "http://${APP_HOST}:${APP_PORT}/api/device" \
      --data-urlencode "name=core-rtr-01.lab.test' OR '1'='1"
    echo ""
    echo "[3] Benign /api/ping?host=127.0.0.1"
    curl -sS -w "\nHTTP %{http_code}\n" -G "http://${APP_HOST}:${APP_PORT}/api/ping" \
      --data-urlencode "host=127.0.0.1"
    echo ""
    echo "[4] CMDi marker test /api/ping?host=127.0.0.1; echo lab-marker-ok"
    curl -sS -w "\nHTTP %{http_code}\n" -G "http://${APP_HOST}:${APP_PORT}/api/ping" \
      --data-urlencode "host=127.0.0.1; echo lab-marker-ok"
    echo ""
    echo "[5] Safe control /api/status?name=edge-fw-01.lab.test"
    curl -sS -w "\nHTTP %{http_code}\n" -G "http://${APP_HOST}:${APP_PORT}/api/status" \
      --data-urlencode "name=edge-fw-01.lab.test"
    echo ""
    echo "[6] Safe control rejected input /api/status?name=edge-fw-01.lab.test' OR '1'='1"
    curl -sS -w "\nHTTP %{http_code}\n" -G "http://${APP_HOST}:${APP_PORT}/api/status" \
      --data-urlencode "name=edge-fw-01.lab.test' OR '1'='1"
  } | tee "$smoke_out"

  kill "$APP_PID" 2>/dev/null || true
  wait "$APP_PID" 2>/dev/null || true
  APP_PID=""
}

echo "=== [7/8] Live smoke + OpenAnt scan on app_vuln ==="
run_smoke_tests "$LAB_DIR/lab/app_vuln/app.py" "vuln" "$OUT_DIR/live_vuln_smoke.txt"

rm -rf "$OUT_DIR/scan_vuln"
VULN_START=$(date +%s)
VULN_RC=0
openant scan "$LAB_DIR/lab/app_vuln" -l python --verify --llm-config local --workers 1 -o "$OUT_DIR/scan_vuln" \
  2>&1 | tee "$OUT_DIR/scan_vuln.log" || VULN_RC=${PIPESTATUS[0]}
VULN_END=$(date +%s)
VULN_ELAPSED=$((VULN_END - VULN_START))
echo "app_vuln scan exit_code=$VULN_RC elapsed_s=$VULN_ELAPSED"
if [[ "$VULN_RC" -ne 0 && "$VULN_RC" -ne 1 ]]; then
  echo "ERROR: openant scan on app_vuln failed with exit code $VULN_RC" >&2
  exit "$VULN_RC"
fi

echo "=== [8/8] Live smoke + OpenAnt scan on app_fixed ==="
run_smoke_tests "$LAB_DIR/lab/app_fixed/app.py" "fixed" "$OUT_DIR/live_fixed_smoke.txt"

rm -rf "$OUT_DIR/scan_fixed"
FIXED_START=$(date +%s)
FIXED_RC=0
openant scan "$LAB_DIR/lab/app_fixed" -l python --verify --llm-config local --workers 1 -o "$OUT_DIR/scan_fixed" \
  2>&1 | tee "$OUT_DIR/scan_fixed.log" || FIXED_RC=${PIPESTATUS[0]}
FIXED_END=$(date +%s)
FIXED_ELAPSED=$((FIXED_END - FIXED_START))
echo "app_fixed scan exit_code=$FIXED_RC elapsed_s=$FIXED_ELAPSED"
if [[ "$FIXED_RC" -ne 0 && "$FIXED_RC" -ne 1 ]]; then
  echo "ERROR: openant scan on app_fixed failed with exit code $FIXED_RC" >&2
  exit "$FIXED_RC"
fi

{
  echo "vuln_scan_rc=$VULN_RC"
  echo "vuln_scan_elapsed_s=$VULN_ELAPSED"
  echo "fixed_scan_rc=$FIXED_RC"
  echo "fixed_scan_elapsed_s=$FIXED_ELAPSED"
} | tee "$OUT_DIR/run_summary.txt"

echo "=== Done! Outputs written to $OUT_DIR ==="
