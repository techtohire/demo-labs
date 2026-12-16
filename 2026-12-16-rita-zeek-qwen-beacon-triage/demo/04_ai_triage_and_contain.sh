#!/usr/bin/env bash
# Demo Step 04: Run Local LLM (qwen4-35b-a3b) Beacon Triage & Interactive Human-Approved Containment.
# Run on demo-lab or directly on sensor: bash ~/rita-lab/demo/04_ai_triage_and_contain.sh
# NOTE: LLM_BASE_URL and LLM_API_KEY are loaded strictly from ~/rita-lab/.env (mode 600) and never printed.

set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_demo.sh
source "${SCRIPT_DIR}/lib_demo.sh"

EXPORT_IN="${1:-/tmp/demo_rita_export.json}"
TRIAGE_OUT="/tmp/demo_triage_result.json"
RULE_NUM="${RULE_NUM:-100}"

banner "Step 04: AI Beacon Triage (qwen4-35b-a3b) & Human-Approved Containment"

step "1. Check local LLM API connectivity (endpoint URL and key are strictly redacted)"
run_on_sensor '~/rita-lab/.venv/bin/python ~/rita-lab/triage/triage.py health'

step "2. Inspect baseline VyOS 1.5 firewall on vyos-r1 (before containment)"
run_on_sensor '~/rita-lab/.venv/bin/python ~/rita-lab/triage/triage.py show-fw'

step "3. Send RITA v5 + Zeek candidate JSON to qwen4-35b-a3b (enable_thinking=false)"
run_on_sensor "~/rita-lab/.venv/bin/python ~/rita-lab/triage/triage.py analyze --input ${EXPORT_IN} --save-json ${TRIAGE_OUT}"

step "4. Review proposed VyOS 1.5 rule ${RULE_NUM} and approve interactively ([y/N])"
warn "Human-in-the-loop gate: inspect the proposed VyOS 1.5 commands and type 'y' to commit on vyos-r1."
run_on_sensor_tty "~/rita-lab/.venv/bin/python ~/rita-lab/triage/triage.py apply --input ${TRIAGE_OUT} --rule ${RULE_NUM}"

note "Step 04 complete. Proceed to demo/05_verify_and_rollback.sh to verify containment and roll back."
