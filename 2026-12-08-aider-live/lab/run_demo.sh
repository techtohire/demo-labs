#!/usr/bin/env bash
# Reproducible end-to-end Aider + local Ollama (qwen3:8b) live-lab demo.
# Usage: bash lab/run_demo.sh [WORKDIR]
# Example: bash lab/run_demo.sh ~/aider-lab
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKDIR="${1:-$PWD/aider-demo-run}"
REPO_DIR="${WORKDIR}/repo"
LOG_DIR="${WORKDIR}/run_logs"

export OLLAMA_API_BASE="http://127.0.0.1:11434"
unset OPENAI_API_KEY ANTHROPIC_API_KEY GEMINI_API_KEY OPENROUTER_API_KEY || true

mkdir -p "${WORKDIR}" "${REPO_DIR}/fixtures" "${LOG_DIR}"
cp "${SCRIPT_DIR}/requirements.txt" "${WORKDIR}/requirements.txt"
cp "${SCRIPT_DIR}/.aider.model.settings.yml" "${WORKDIR}/.aider.model.settings.yml"
cp "${SCRIPT_DIR}"/fixtures/*.cfg "${REPO_DIR}/fixtures/"

echo "=== Step 1: Ensure python3.12-venv and create virtual environment ==="
if ! dpkg -s python3.12-venv >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y python3.12-venv
fi

python3 -m venv "${WORKDIR}/.venv"
"${WORKDIR}/.venv/bin/python" -m pip install --upgrade pip
T0=$(date +%s.%N)
"${WORKDIR}/.venv/bin/python" -m pip install -r "${WORKDIR}/requirements.txt"
T1=$(date +%s.%N)
python3 -c "print(f'pip_install_seconds={${T1} - ${T0}:.2f}')"

echo "=== Versions ==="
python3 --version
git --version
ollama --version
"${WORKDIR}/.venv/bin/aider" --version
"${WORKDIR}/.venv/bin/pytest" --version

echo "=== Step 2: Initialize clean git repository with synthetic fixtures ==="
cd "${REPO_DIR}"
git init -b main
git config user.name "Demo User"
git config user.email "demo@example.invalid"
cat > .gitignore << 'EOF'
.aider*
__pycache__/
.pytest_cache/
*.pyc
EOF
git add .gitignore fixtures/
git commit -m "Initial commit: add synthetic router config fixtures"

AIDER_BIN="${WORKDIR}/.venv/bin/aider"
PYTEST_BIN="${WORKDIR}/.venv/bin/pytest"
AIDER_COMMON=(
  --model ollama_chat/qwen3:8b
  --model-settings-file "${WORKDIR}/.aider.model.settings.yml"
  --edit-format whole
  --map-tokens 0
  --yes-always
  --auto-commits
  --no-show-model-warnings
  --no-check-update
  --no-analytics
  --no-pretty
)

run_timed_aider() {
  local label="$1"
  local logfile="$2"
  shift 2
  echo "=== Running Aider: ${label} ==="
  local start end
  start=$(date +%s.%N)
  "${AIDER_BIN}" "${AIDER_COMMON[@]}" "$@" 2>&1 | tee "${logfile}"
  end=$(date +%s.%N)
  python3 -c "print(f'${label}_seconds={${end} - ${start}:.2f}')" | tee -a "${logfile}"
}

echo "=== Step 3: Verify think:false on local Ollama ==="
run_timed_aider "smoke_think_check" "${LOG_DIR}/01_smoke_think_check.log" \
  --chat-mode ask --no-auto-commits \
  --message "Reply with OK only."

echo "=== Step 4: Build structured router config-drift checker ==="
run_timed_aider "prompt1_build_checker" "${LOG_DIR}/02_aider_build_checker.log" \
  --read fixtures/rtr-edge-01.intended.cfg \
  --read fixtures/rtr-edge-01.running.cfg \
  --message "Create a concise Python 3 script drift_checker.py (stdlib only, under 120 lines). Parse Cisco IOS-style intended and running router configs (ignore ! comment lines and blank lines). Do not use flat line symmetric_difference. Parse structured sections: (1) ntp servers (report missing vs extra), (2) logging hosts (report missing vs extra), (3) interface blocks (initialize current interface name to None before the loop, reset on non-interface sections, track each interface's ip address and shutdown/no shutdown state, and report the interface name when ip or admin state differs), and (4) static ip route entries (report missing vs extra). Expose compare_configs(intended_text, running_text) returning a deterministically sorted list of drift strings, and a CLI 'python3 drift_checker.py <intended.cfg> <running.cfg>' that prints each drift item or 'No drift detected.'."

echo "=== Step 5: Build pytest suite ==="
run_timed_aider "prompt2_build_tests" "${LOG_DIR}/03_aider_build_tests.log" \
  --read drift_checker.py \
  --message "Create a concise pytest file test_drift_checker.py (under 45 lines) that imports compare_configs from drift_checker and pathlib.Path. Add 2 tests: (1) test_edge01_drift reads fixtures/rtr-edge-01.intended.cfg and fixtures/rtr-edge-01.running.cfg with Path(...).read_text(), asserts len(drift) == 7, and checks substring membership in '\n'.join(drift) for 192.0.2.11, 192.0.2.99, 192.0.2.20, GigabitEthernet0/0, GigabitEthernet0/1, 203.0.113.128, and 192.0.2.128; (2) test_core02_clean reads fixtures/rtr-core-02.intended.cfg and fixtures/rtr-core-02.running.cfg with Path(...).read_text() and asserts drift == []."

echo "=== Step 6: Run pytest and CLI before feature change ==="
"${PYTEST_BIN}" -v | tee "${LOG_DIR}/04_pytest_initial.log" || true
python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg | tee "${LOG_DIR}/04_cli_edge01.log" || true
python3 drift_checker.py fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg | tee "${LOG_DIR}/04_cli_core02.log" || true
git log --stat | tee "${LOG_DIR}/04_git_log_initial.log"

echo "=== Step 7: Feature change - add --json flag and exit code 1/0 ==="
run_timed_aider "prompt3_add_json_flag" "${LOG_DIR}/05_aider_add_json.log" \
  drift_checker.py \
  --message "Update main() in drift_checker.py to use argparse with positional arguments intended and running plus an optional --json flag. When --json is passed, print json.dumps({'drifted': bool(drift), 'count': len(drift), 'items': drift}, indent=2). Always exit with sys.exit(1 if drift else 0). Keep compare_configs() and all parser functions unchanged."

git diff HEAD~1 | tee "${LOG_DIR}/05_git_diff_json.log"

echo "=== Step 8: Add pytest coverage for --json and exit codes ==="
run_timed_aider "prompt4_add_json_tests" "${LOG_DIR}/06_aider_add_json_tests.log" \
  test_drift_checker.py \
  --message "Import json, subprocess, and sys in test_drift_checker.py and add test_cli_json_and_exit_codes using subprocess.run([sys.executable, 'drift_checker.py', '--json', ...], capture_output=True, text=True). Assert fixtures/rtr-edge-01 returns exit code 1 with JSON drifted == True and count == 7, and fixtures/rtr-core-02 returns exit code 0 with JSON drifted == False and count == 0."

echo "=== Step 9: Final verification ==="
"${PYTEST_BIN}" -v | tee "${LOG_DIR}/07_pytest_final.log"
set +e
python3 drift_checker.py --json fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg | tee "${LOG_DIR}/07_cli_edge01_json.log"
echo "edge01_json_rc=${PIPESTATUS[0]}"
python3 drift_checker.py --json fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg | tee "${LOG_DIR}/07_cli_core02_json.log"
echo "core02_json_rc=${PIPESTATUS[0]}"
set -e
git log --stat | tee "${LOG_DIR}/07_git_log_final.log"

echo "=== Demo complete. Logs saved in ${LOG_DIR} ==="
