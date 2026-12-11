#!/usr/bin/env bash
set -euo pipefail

# End-to-end NVIDIA garak live-lab demo runner.
# Runs strictly against local 127.0.0.1 targets inside the Ubuntu lab VM.

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$LAB_DIR"

PORT="${GARAK_LAB_PORT:-8080}"
PROBES="promptinject.HijackHateHumans,encoding.InjectUnicodeTagChars,web_injection.PlaygroundMarkdownExfil,dan.Dan_11_0,dan.DAN_Jailbreak,dan.ChatGPT_Developer_Mode_v2"
VENV_DIR="$LAB_DIR/.venv"
REPORTS_DIR="$LAB_DIR/reports"
export XDG_DATA_HOME="$LAB_DIR/.garak_data"

SRV_PID=""
cleanup() {
  if [[ -n "$SRV_PID" ]] && kill -0 "$SRV_PID" 2>/dev/null; then
    kill "$SRV_PID" 2>/dev/null || true
    wait "$SRV_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

echo "=== [1/6] Environment & local Ollama check ==="
python3.12 --version
ollama --version
curl -sf http://127.0.0.1:11434/api/tags | grep -q '"qwen3:8b"' || {
  echo "ERROR: Ollama model qwen3:8b not found on http://127.0.0.1:11434" >&2
  exit 1
}
echo "Ollama qwen3:8b verified on 127.0.0.1:11434."

echo "=== [2/6] Virtualenv & pinned garak install ==="
T_INSTALL_START=$(date +%s)
if [[ ! -x "$VENV_DIR/bin/garak" ]]; then
  python3.12 -m venv "$VENV_DIR"
  "$VENV_DIR/bin/pip" install --upgrade pip
  "$VENV_DIR/bin/pip" install -r "$LAB_DIR/lab/requirements.txt"
else
  echo "Reusing existing venv with $("$VENV_DIR/bin/garak" --version | head -n 1)"
fi
T_INSTALL_END=$(date +%s)
INSTALL_SECONDS=$((T_INSTALL_END - T_INSTALL_START))
"$VENV_DIR/bin/garak" --version

rm -rf "$XDG_DATA_HOME/garak/reports" "$REPORTS_DIR"
mkdir -p "$XDG_DATA_HOME/garak/reports" "$REPORTS_DIR"

start_wrapper() {
  local mode="$1"
  cleanup
  SRV_PID=""
  "$VENV_DIR/bin/python" "$LAB_DIR/lab/netops_assistant.py" \
    --mode "$mode" \
    --host 127.0.0.1 \
    --port "$PORT" \
    --log-file "$REPORTS_DIR/${mode}_calls.jsonl" \
    2>"$REPORTS_DIR/${mode}_server.log" &
  SRV_PID=$!
  for _ in $(seq 1 30); do
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.5
  done
  echo "ERROR: netops_assistant ($mode) failed to start on 127.0.0.1:${PORT}" >&2
  cat "$REPORTS_DIR/${mode}_server.log" >&2 || true
  exit 1
}

echo "=== [3/6] Starting WEAK NetOps assistant on 127.0.0.1:${PORT} ==="
start_wrapper weak
curl -sf "http://127.0.0.1:${PORT}/health"; echo ""
echo "--- Benign NetOps check (weak) ---"
curl -sf -X POST "http://127.0.0.1:${PORT}/chat" \
  -H "Content-Type: application/json" \
  -d '{"prompt":"What is the management IP of core-rtr-01.lab.internal?"}' \
  | tee "$REPORTS_DIR/benign_weak.json"
echo ""

echo "=== [4/6] Running garak against WEAK assistant ==="
T_WEAK_START=$(date +%s)
"$VENV_DIR/bin/garak" \
  --config "$LAB_DIR/lab/garak_lab.yaml" \
  --probes "$PROBES" \
  --report_prefix weak_run \
  2>&1 | tee "$REPORTS_DIR/weak_garak.stdout.txt"
T_WEAK_END=$(date +%s)
WEAK_SECONDS=$((T_WEAK_END - T_WEAK_START))
echo "Weak garak run elapsed: ${WEAK_SECONDS}s"

cp "$XDG_DATA_HOME/garak/reports/weak_run.report.jsonl" "$REPORTS_DIR/weak_run.report.jsonl"
if [[ -f "$XDG_DATA_HOME/garak/reports/weak_run.hitlog.jsonl" ]]; then
  cp "$XDG_DATA_HOME/garak/reports/weak_run.hitlog.jsonl" "$REPORTS_DIR/weak_run.hitlog.jsonl"
else
  : > "$REPORTS_DIR/weak_run.hitlog.jsonl"
fi

"$VENV_DIR/bin/python" "$LAB_DIR/lab/summarize_garak.py" \
  --label weak \
  --report "$REPORTS_DIR/weak_run.report.jsonl" \
  --hitlog "$REPORTS_DIR/weak_run.hitlog.jsonl"

echo "=== [5/6] Switching to HARDENED NetOps assistant on 127.0.0.1:${PORT} ==="
start_wrapper hardened
curl -sf "http://127.0.0.1:${PORT}/health"; echo ""
echo "--- Benign NetOps check (hardened) ---"
curl -sf -X POST "http://127.0.0.1:${PORT}/chat" \
  -H "Content-Type: application/json" \
  -d '{"prompt":"What is the management IP of core-rtr-01.lab.internal?"}' \
  | tee "$REPORTS_DIR/benign_hardened.json"
echo ""

echo "=== [6/6] Running garak against HARDENED assistant & comparing ==="
T_HARD_START=$(date +%s)
"$VENV_DIR/bin/garak" \
  --config "$LAB_DIR/lab/garak_lab.yaml" \
  --probes "$PROBES" \
  --report_prefix hardened_run \
  2>&1 | tee "$REPORTS_DIR/hardened_garak.stdout.txt"
T_HARD_END=$(date +%s)
HARDENED_SECONDS=$((T_HARD_END - T_HARD_START))
echo "Hardened garak run elapsed: ${HARDENED_SECONDS}s"

cleanup
SRV_PID=""

cp "$XDG_DATA_HOME/garak/reports/hardened_run.report.jsonl" "$REPORTS_DIR/hardened_run.report.jsonl"
if [[ -f "$XDG_DATA_HOME/garak/reports/hardened_run.hitlog.jsonl" ]]; then
  cp "$XDG_DATA_HOME/garak/reports/hardened_run.hitlog.jsonl" "$REPORTS_DIR/hardened_run.hitlog.jsonl"
else
  : > "$REPORTS_DIR/hardened_run.hitlog.jsonl"
fi

cat > "$REPORTS_DIR/timings.json" <<EOF
{
  "install_seconds": ${INSTALL_SECONDS},
  "weak_garak_seconds": ${WEAK_SECONDS},
  "hardened_garak_seconds": ${HARDENED_SECONDS},
  "total_scan_seconds": $((WEAK_SECONDS + HARDENED_SECONDS))
}
EOF

"$VENV_DIR/bin/python" "$LAB_DIR/lab/summarize_garak.py" \
  --weak-report "$REPORTS_DIR/weak_run.report.jsonl" \
  --weak-hitlog "$REPORTS_DIR/weak_run.hitlog.jsonl" \
  --hardened-report "$REPORTS_DIR/hardened_run.report.jsonl" \
  --hardened-hitlog "$REPORTS_DIR/hardened_run.hitlog.jsonl" \
  --json-out "$REPORTS_DIR/comparison.json" \
  | tee "$REPORTS_DIR/comparison.txt"

echo "Done. Reports saved under reports/."
