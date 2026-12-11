#!/usr/bin/env bash
# End-to-end ByteDance DeerFlow v2.2.0 NetOps research assistant demo runner.
# Runs inside the Ubuntu 24.04 lab vee em against local Ollama (qwen3:8b).
#
# Usage:
#   ./run_deerflow_demo.sh [TARGET_DIR]
#   TARGET_DIR defaults to "$HOME/swarm-deer".
#   The operator can pass "$HOME/deerflow-lab" when recording live.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${1:-$HOME/swarm-deer}"

# shellcheck source=versions.env
source "$SCRIPT_DIR/versions.env"

export PATH="$HOME/.local/bin:$PATH"

echo "=== [1/6] Checking local prerequisites (Ollama + uv) ==="
ollama list | grep -q "^${OLLAMA_MODEL}" || {
  echo "ERROR: Ollama model ${OLLAMA_MODEL} is not pulled locally." >&2
  exit 1
}

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
uv --version

echo "=== [2/6] Cloning ByteDance DeerFlow ${DEERFLOW_TAG} into ${TARGET_DIR}/deer-flow ==="
mkdir -p "$TARGET_DIR/fixtures" "$TARGET_DIR/data" "$TARGET_DIR/outputs"
if [ ! -d "$TARGET_DIR/deer-flow/.git" ]; then
  git clone --depth 1 --branch "$DEERFLOW_TAG" "$DEERFLOW_REPO" "$TARGET_DIR/deer-flow"
fi
ACTUAL_COMMIT="$(git -C "$TARGET_DIR/deer-flow" rev-parse HEAD)"
echo "DeerFlow commit: $ACTUAL_COMMIT (pinned: $DEERFLOW_COMMIT)"

echo "=== [3/6] Installing backend with native Ollama extra (uv sync --locked --extra ollama) ==="
(
  cd "$TARGET_DIR/deer-flow/backend"
  uv sync --locked --extra ollama
)

echo "=== [4/6] Staging local AS 65100 fixtures and rendering config.yaml ==="
cp -f "$SCRIPT_DIR"/fixtures/*.md "$TARGET_DIR/fixtures/"
cp -f "$SCRIPT_DIR/versions.env" "$TARGET_DIR/versions.env"
cp -f "$SCRIPT_DIR/run_demo_client.py" "$TARGET_DIR/run_demo_client.py"
sed "s|__BASE_DIR__|${TARGET_DIR}|g" "$SCRIPT_DIR/config.yaml.tmpl" > "$TARGET_DIR/config.yaml"

# Start from a clean memory directory so persistence is demonstrated from scratch
rm -rf "$TARGET_DIR/data/memory"

echo "=== [5/6] Running DeerFlowClient demo (BGP brief + DeerMem correction + fresh-session recall) ==="
(
  cd "$TARGET_DIR/deer-flow/backend"
  DEER_FLOW_HOME="$TARGET_DIR/data" \
  DEER_FLOW_CONFIG_PATH="$TARGET_DIR/config.yaml" \
  uv run python -u "$TARGET_DIR/run_demo_client.py" "$TARGET_DIR"
)

echo "=== [6/6] Verifying DeerFlow FastAPI Gateway + Swagger UI on 127.0.0.1:8001 ==="
GW_LOG="$TARGET_DIR/outputs/gateway.log"
GW_PID=""
cleanup() {
  if [ -n "$GW_PID" ] && kill -0 "$GW_PID" 2>/dev/null; then
    kill "$GW_PID" 2>/dev/null || true
    wait "$GW_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

(
  cd "$TARGET_DIR/deer-flow/backend"
  DEER_FLOW_HOME="$TARGET_DIR/data" \
  DEER_FLOW_CONFIG_PATH="$TARGET_DIR/config.yaml" \
  uv run uvicorn app.gateway.app:app --host 127.0.0.1 --port 8001 >"$GW_LOG" 2>&1
) &
GW_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8001/health >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

python3 - "$TARGET_DIR/outputs/05_gateway_checks.json" <<'PY'
import json, sys, urllib.request

endpoints = [
    ("health", "http://127.0.0.1:8001/health"),
    ("models", "http://127.0.0.1:8001/api/models"),
    ("memory", "http://127.0.0.1:8001/api/memory"),
    ("docs", "http://127.0.0.1:8001/docs"),
]
results = {}
for name, url in endpoints:
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            body = r.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(body)
            except Exception:
                parsed = body[:400]
            results[name] = {"status": r.status, "url": url, "body": parsed}
    except Exception as exc:
        results[name] = {"status": "error", "url": url, "error": str(exc)}

with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump(results, fh, indent=2, ensure_ascii=False)
    fh.write("\n")
print("Gateway check statuses:", {k: v["status"] for k, v in results.items()})
PY

echo "=== All demo outputs written to ${TARGET_DIR}/outputs ==="
ls -la "$TARGET_DIR/outputs"
