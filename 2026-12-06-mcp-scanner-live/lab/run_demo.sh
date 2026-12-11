#!/usr/bin/env bash
# End-to-end live lab runner for Cisco MCP Scanner (cisco-ai-mcp-scanner==4.8.8).
# Runs strictly against local 127.0.0.1 MCP servers inside the lab vee em.
# Usage:
#   bash lab/run_demo.sh                 # defaults to LAB_DIR=$HOME/swarm-mcps
#   LAB_DIR=$HOME/mcpscan-lab bash lab/run_demo.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="${LAB_DIR:-$HOME/swarm-mcps}"
OUT_DIR="$LAB_DIR/out"
VENV_DIR="$LAB_DIR/.venv"
RUN_LLM="${RUN_LLM:-1}"

mkdir -p "$LAB_DIR" "$OUT_DIR"

CLEAN_PID=""
POISON_PID=""

cleanup() {
  for pid in "${CLEAN_PID:-}" "${POISON_PID:-}"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
  done
}
trap cleanup EXIT INT TERM

wait_for_port() {
  local port="$1"
  local label="$2"
  local attempts=40
  for ((i=1; i<=attempts; i++)); do
    if python3 -c "import socket,sys; s=socket.socket(); s.settimeout(0.5); rc=s.connect_ex(('127.0.0.1', ${port})); s.close(); sys.exit(0 if rc==0 else 1)" 2>/dev/null; then
      echo "[ready] $label listening on 127.0.0.1:${port}"
      return 0
    fi
    sleep 0.25
  done
  echo "[error] $label did not start on 127.0.0.1:${port}" >&2
  return 1
}

time_cmd() {
  local label="$1"
  local outfile="$2"
  shift 2
  local t0 t1 elapsed rc
  t0="$(date +%s.%N)"
  set +e
  "$@" >"$outfile" 2>&1
  rc=$?
  set -e
  t1="$(date +%s.%N)"
  elapsed="$(python3 -c "print(f'{float(${t1}) - float(${t0}):.3f}')")"
  echo "${label}|rc=${rc}|elapsed_s=${elapsed}" | tee -a "$OUT_DIR/timings.txt"
  return 0
}

echo "=== Cisco MCP Scanner Live Lab (127.0.0.1 targets only) ==="
: > "$OUT_DIR/timings.txt"

# 1. Install uv if missing, create Python 3.12 venv, install pinned packages
if ! command -v uv >/dev/null 2>&1; then
  if [[ -x "$HOME/.local/bin/uv" ]]; then
    export PATH="$HOME/.local/bin:$PATH"
  else
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$HOME/.local/bin:$PATH"
  fi
fi

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  uv venv --python 3.12 "$VENV_DIR"
fi

uv pip install --python "$VENV_DIR/bin/python" -r "$SCRIPT_DIR/requirements.txt"

PY_BIN="$VENV_DIR/bin/python"
SCANNER="$VENV_DIR/bin/mcp-scanner"

# Apply tiny disclosed opt-in patch so MCP_SCANNER_LLM_THINK=false disables
# qwen3:8b thinking tokens on CPU-only local Ollama (avoids >180s timeouts).
SITE_PKGS="$("$PY_BIN" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"
LLM_ANALYZER_PY="$SITE_PKGS/mcpscanner/core/analyzers/llm_analyzer.py"
if [[ -f "$SCRIPT_DIR/patches/ollama_think_false.patch" ]] && ! grep -q "MCP_SCANNER_LLM_THINK" "$LLM_ANALYZER_PY"; then
  patch -p1 -d "$SITE_PKGS" < "$SCRIPT_DIR/patches/ollama_think_false.patch"
fi

# 2. Record exact versions
{
  echo "python: $($PY_BIN --version)"
  echo "uv: $(uv --version)"
  echo "ollama: $(ollama --version 2>/dev/null || echo 'not installed')"
  echo "--- pinned packages ---"
  uv pip list --python "$PY_BIN" | grep -E '^(cisco-ai-mcp-scanner|mcp |mcp-|yara-python|litellm|uvicorn|fastapi|pydantic )' || true
} | tee "$OUT_DIR/versions.txt"

# 3. Start clean (8001) and poisoned (8002) local MCP servers
"$PY_BIN" "$SCRIPT_DIR/servers/clean_netops_server.py" --port 8001 >"$OUT_DIR/server_clean.log" 2>&1 &
CLEAN_PID=$!
"$PY_BIN" "$SCRIPT_DIR/servers/poisoned_netops_server.py" --port 8002 >"$OUT_DIR/server_poisoned.log" 2>&1 &
POISON_PID=$!

wait_for_port 8001 "netops-clean"
wait_for_port 8002 "netops-poisoned"

# 4. Offline scans: YARA (primary security comparison), readiness, config, protocol
time_cmd "scan_clean_yara_summary" "$OUT_DIR/scan_clean_yara.txt" \
  "$SCANNER" --analyzers yara --format summary remote --server-url http://127.0.0.1:8001/mcp

time_cmd "scan_clean_yara_raw" "$OUT_DIR/scan_clean_yara.json" \
  "$SCANNER" --analyzers yara --format raw remote --server-url http://127.0.0.1:8001/mcp

time_cmd "scan_poisoned_yara_detailed" "$OUT_DIR/scan_poisoned_yara.txt" \
  "$SCANNER" --analyzers yara --format detailed remote --server-url http://127.0.0.1:8002/mcp

time_cmd "scan_poisoned_yara_raw" "$OUT_DIR/scan_poisoned_yara.json" \
  "$SCANNER" --analyzers yara --format raw remote --server-url http://127.0.0.1:8002/mcp

time_cmd "scan_poisoned_yara_readiness_detailed" "$OUT_DIR/scan_poisoned_yara_readiness.txt" \
  "$SCANNER" --analyzers yara,readiness --format detailed remote --server-url http://127.0.0.1:8002/mcp

(
  cd "$SCRIPT_DIR"
  time_cmd "scan_config_yara_summary" "$OUT_DIR/scan_config_yara.txt" \
    "$SCANNER" --analyzers yara --format summary config --config-path ./mcp_config.json
)

time_cmd "scan_protocol_clean" "$OUT_DIR/scan_protocol_clean.txt" \
  "$SCANNER" protocol --server-url http://127.0.0.1:8001/mcp

# 5. Local Ollama LLM analyzer scan (qwen3:8b on 127.0.0.1:11434, think=false, no cloud API keys)
if [[ "$RUN_LLM" == "1" ]] && curl -sf http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
  export MCP_SCANNER_LLM_API_KEY="ollama"
  export MCP_SCANNER_LLM_MODEL="ollama_chat/qwen3:8b"
  export MCP_SCANNER_LLM_BASE_URL="http://127.0.0.1:11434"
  export MCP_SCANNER_DEFAULT_LLM_MAX_TOKENS="1024"
  export MCP_SCANNER_LLM_TIMEOUT="300"
  export MCP_SCANNER_LLM_THINK="false"

  time_cmd "scan_poisoned_yara_llm_detailed" "$OUT_DIR/scan_poisoned_llm.txt" \
    "$SCANNER" --analyzers yara,llm --llm-timeout 300 --format detailed remote --server-url http://127.0.0.1:8002/mcp
else
  echo "scan_poisoned_llm|skipped" | tee -a "$OUT_DIR/timings.txt"
fi

# 6. Remediate poisoned server: restart port 8002 with --fixed and re-scan
if kill -0 "$POISON_PID" 2>/dev/null; then
  kill "$POISON_PID" 2>/dev/null || true
  wait "$POISON_PID" 2>/dev/null || true
fi
POISON_PID=""

"$PY_BIN" "$SCRIPT_DIR/servers/poisoned_netops_server.py" --port 8002 --fixed >"$OUT_DIR/server_fixed.log" 2>&1 &
POISON_PID=$!
wait_for_port 8002 "netops-fixed"

time_cmd "scan_fixed_yara_summary" "$OUT_DIR/scan_fixed_yara.txt" \
  "$SCANNER" --analyzers yara --format summary remote --server-url http://127.0.0.1:8002/mcp

time_cmd "scan_fixed_yara_raw" "$OUT_DIR/scan_fixed_yara.json" \
  "$SCANNER" --analyzers yara --format raw remote --server-url http://127.0.0.1:8002/mcp

echo "=== Completed live lab run. Outputs saved in $OUT_DIR ==="
ls -la "$OUT_DIR"
