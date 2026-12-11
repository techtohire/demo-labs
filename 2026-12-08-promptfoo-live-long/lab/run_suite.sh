#!/usr/bin/env bash
# Run one promptfoo suite against the local lab chatbot (127.0.0.1 targets ONLY).
# usage: lab/run_suite.sh <new-output-dir> <app-file> <config> [<config> ...]
# Writes into a NEW output folder every time and never deletes anything.
set -uo pipefail
export PROMPTFOO_DISABLE_TELEMETRY=1 PROMPTFOO_DISABLE_UPDATE=1
OUT="$1"; APP="$2"; shift 2
PORT=8088; PF=./node_modules/.bin/promptfoo
[ -e "$OUT" ] && { echo "refusing: $OUT already exists, pick a new folder"; exit 2; }
mkdir -p "$OUT"
echo "promptfoo $($PF --version) | node $(node -v) | app $APP | num_predict ${NUM_PREDICT:-128} | probes ${PROBES_FILE:-testdata/probes.json}" | tee "$OUT/versions.txt"
python3 "$APP" --port $PORT --config testdata/lab_config.json --log-file "$OUT/timings.jsonl" > "$OUT/app.log" 2>&1 &
APP_PID=$!; trap 'kill $APP_PID 2>/dev/null; wait $APP_PID 2>/dev/null' EXIT
for _ in $(seq 1 30); do curl -fsS 127.0.0.1:$PORT/health >/dev/null 2>&1 && break; sleep 0.5; done
echo "chatbot up: $(curl -fsS 127.0.0.1:$PORT/health)"
for C in "$@"; do
  N=$(basename "$C" .yaml | sed 's/^promptfooconfig\.//')
  echo "=== EVAL $N START $(date +%T) ==="
  T0=$(date +%s)
  $PF eval -c "$C" --no-cache --no-progress-bar ${PF_ARGS:-} -o "$OUT/eval_$N.json" 2>&1 | tee "$OUT/eval_$N.txt"
  RC=${PIPESTATUS[0]}
  echo "=== EVAL $N DONE exit=$RC wall=$(( $(date +%s) - T0 ))s ===" | tee -a "$OUT/versions.txt"
done
python3 lab/score.py "$OUT" | tee "$OUT/summary.txt"
echo "=== SUITE DONE ==="
