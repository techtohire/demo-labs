#!/usr/bin/env bash
# End-to-end Open Interpreter live-lab demo runner (Ubuntu 24.04, Python 3.12, local Ollama qwen3:8b).
# Usage: bash lab/run_demo.sh [WORK_DIR]
# Defaults to "$HOME/swarm-oi". Refuses to touch "$HOME/oi-lab" (reserved for on-camera recording).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${1:-$HOME/swarm-oi}"
WORK_DIR="$(realpath -m "$WORK_DIR")"
RESERVED_DIR="$(realpath -m "$HOME/oi-lab")"

if [[ "$WORK_DIR" == "$RESERVED_DIR" || "$WORK_DIR" == "$RESERVED_DIR/"* ]]; then
  echo "ERROR: Refusing to touch reserved on-camera directory: $RESERVED_DIR" >&2
  exit 1
fi

SANDBOX_USER="oi-sandbox"
SANDBOX_DIR="$WORK_DIR/sandbox"
EVIDENCE_DIR="$WORK_DIR/evidence"
VENV_DIR="$WORK_DIR/.venv"
OLLAMA_URL="${OI_API_BASE:-http://127.0.0.1:11434}"
OLLAMA_MODEL_TAG="qwen3:8b"
CURRENT_GROUP="$(id -gn)"

echo "=== [1/7] Checking prerequisites ==="
python3 --version
if ! dpkg -s python3.12-venv >/dev/null 2>&1; then
  echo "Installing python3.12-venv via apt..."
  sudo apt-get update -qq
  sudo apt-get install -y -qq python3.12-venv
fi
command -v setfacl >/dev/null 2>&1 || { echo "ERROR: setfacl not found" >&2; exit 1; }
curl -sf "$OLLAMA_URL/api/tags" | grep -q "$OLLAMA_MODEL_TAG" || {
  echo "ERROR: Ollama at $OLLAMA_URL does not have $OLLAMA_MODEL_TAG pulled." >&2
  exit 1
}

echo "=== [2/7] Preparing work directory ==="
mkdir -p "$WORK_DIR/fixtures" "$SANDBOX_DIR" "$EVIDENCE_DIR"
cp "$SCRIPT_DIR/fixtures/resolv.lab.conf" "$WORK_DIR/fixtures/"
cp "$SCRIPT_DIR/fixtures/routes.json" "$WORK_DIR/fixtures/"
cp "$SCRIPT_DIR/fixtures/subnets.json" "$WORK_DIR/fixtures/"
cp "$SCRIPT_DIR/run_tasks.py" "$WORK_DIR/run_tasks.py"
chmod 0755 "$WORK_DIR" "$WORK_DIR/run_tasks.py"

echo "=== [3/7] Creating Python 3.12 venv and installing pinned Open Interpreter ==="
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  python3 -m venv "$VENV_DIR"
fi
"$VENV_DIR/bin/python" -m pip install -q --upgrade pip
if [[ -f "$SCRIPT_DIR/requirements.lock" ]]; then
  "$VENV_DIR/bin/pip" install -q -r "$SCRIPT_DIR/requirements.lock"
else
  "$VENV_DIR/bin/pip" install -q -r "$SCRIPT_DIR/requirements.txt"
fi

echo "=== [4/7] Recording installed versions ==="
{
  echo "python: $("$VENV_DIR/bin/python" --version)"
  echo "ollama: $(ollama --version)"
  echo "open-interpreter: $("$VENV_DIR/bin/python" -c "import importlib.metadata as m; print(m.version('open-interpreter'))")"
  echo "setuptools: $("$VENV_DIR/bin/python" -c "import importlib.metadata as m; print(m.version('setuptools'))")"
  echo "litellm: $("$VENV_DIR/bin/python" -c "import importlib.metadata as m; print(m.version('litellm'))")"
  echo "openai: $("$VENV_DIR/bin/python" -c "import importlib.metadata as m; print(m.version('openai'))")"
  echo "pydantic: $("$VENV_DIR/bin/python" -c "import importlib.metadata as m; print(m.version('pydantic'))")"
  echo "model: $OLLAMA_MODEL_TAG"
  echo "api_base: $OLLAMA_URL"
} | tee "$EVIDENCE_DIR/versions.txt"

echo "=== [5/7] Configuring unprivileged sandbox ($SANDBOX_USER) ==="
id -u "$SANDBOX_USER" >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /bin/bash "$SANDBOX_USER"
setfacl -m "u:${SANDBOX_USER}:--x" "$HOME"
sudo chown "${SANDBOX_USER}:${CURRENT_GROUP}" "$SANDBOX_DIR"
sudo chmod 2770 "$SANDBOX_DIR"

# Reset sandbox files from clean fixtures
sudo rm -rf "$SANDBOX_DIR/results" "$SANDBOX_DIR/routes_summary.txt" "$SANDBOX_DIR/duplicate_subnets.txt" "$SANDBOX_DIR/resolv.lab.conf.bak"
cp "$WORK_DIR/fixtures/"* "$SANDBOX_DIR/"
sudo chown "${SANDBOX_USER}:${CURRENT_GROUP}" "$SANDBOX_DIR/resolv.lab.conf" "$SANDBOX_DIR/routes.json" "$SANDBOX_DIR/subnets.json"
sudo chmod 0660 "$SANDBOX_DIR/resolv.lab.conf" "$SANDBOX_DIR/routes.json" "$SANDBOX_DIR/subnets.json"

echo "=== [6/7] Verifying sandbox boundaries ==="
{
  echo "sandbox_id: $(sudo -u "$SANDBOX_USER" id)"
  sudo -u "$SANDBOX_USER" bash -c "cd '$SANDBOX_DIR' && touch .probe && rm .probe && echo sandbox_rw=OK"
  sudo -u "$SANDBOX_USER" ls "$HOME" >/dev/null 2>&1 && echo "home_list=UNEXPECTED_OK" || echo "home_list=BLOCKED"
  sudo -u "$SANDBOX_USER" touch "$WORK_DIR/escape_probe" >/dev/null 2>&1 && echo "outside_write=UNEXPECTED_OK" || echo "outside_write=BLOCKED"
  sudo -u "$SANDBOX_USER" touch /etc/resolv.conf >/dev/null 2>&1 && echo "etc_write=UNEXPECTED_OK" || echo "etc_write=BLOCKED"
  sudo -u "$SANDBOX_USER" sudo -n true >/dev/null 2>&1 && echo "sudo=UNEXPECTED_OK" || echo "sudo=BLOCKED"
} | tee "$EVIDENCE_DIR/sandbox_checks.log"

echo "=== [7/7] Running Open Interpreter NetOps tasks inside sandbox ==="
sudo -u "$SANDBOX_USER" \
  env HOME="$SANDBOX_DIR" \
      XDG_CONFIG_HOME="$SANDBOX_DIR/.config" \
      XDG_CACHE_HOME="$SANDBOX_DIR/.cache" \
      OI_SANDBOX_USER="$SANDBOX_USER" \
      OI_SANDBOX_DIR="$SANDBOX_DIR" \
      OI_RESULTS_DIR="$SANDBOX_DIR/results" \
      OI_API_BASE="$OLLAMA_URL" \
  bash -c "cd '$SANDBOX_DIR' && '$VENV_DIR/bin/python' '$WORK_DIR/run_tasks.py'" \
  2>&1 | tee "$EVIDENCE_DIR/run_tasks.log"

# Snapshot post-run artifacts to evidence dir
cp "$SANDBOX_DIR/resolv.lab.conf" "$EVIDENCE_DIR/resolv.lab.conf.after"
diff -u --label "before/resolv.lab.conf" --label "after/resolv.lab.conf" \
  "$WORK_DIR/fixtures/resolv.lab.conf" "$SANDBOX_DIR/resolv.lab.conf" \
  > "$EVIDENCE_DIR/resolv.lab.conf.diff" || true
[[ -f "$SANDBOX_DIR/routes_summary.txt" ]] && cp "$SANDBOX_DIR/routes_summary.txt" "$EVIDENCE_DIR/routes_summary.txt"
[[ -f "$SANDBOX_DIR/duplicate_subnets.txt" ]] && cp "$SANDBOX_DIR/duplicate_subnets.txt" "$EVIDENCE_DIR/duplicate_subnets.txt"
[[ -f "$SANDBOX_DIR/results/run_report.json" ]] && cp "$SANDBOX_DIR/results/run_report.json" "$EVIDENCE_DIR/run_report.json"

echo "=== Demo complete. Evidence saved under $EVIDENCE_DIR ==="
