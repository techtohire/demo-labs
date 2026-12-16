#!/usr/bin/env bash
# Step 03: Evaluate live baseline router JSON with Conftest (expected: 20 violations),
# then run policy/audit.py so qwen4-35b-a3b explains every violation in plain English
# and proposes validated device remediation commands (audit-only; nothing applied).
#
# Usage:
#   ./demo/03_conftest_audit_ai_fix.sh             # Run Conftest + live LLM audit.py
#   ./demo/03_conftest_audit_ai_fix.sh --cached    # Run Conftest + show saved policy/audit_report.md

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

MODE="live"
if [[ "${1:-}" == "--cached" ]]; then
    MODE="cached"
fi

banner "STEP 03: Conftest Live Audit & AI Plain-English Remediation Proposals"
cd "${LAB_DIR}"

step "Evaluating live router baseline JSON with Conftest"
run_cmd_allow_fail conftest test --no-color -p policy configs/live/frr-core.json configs/live/vyos-r1.json configs/live/vyos-r2.json
info "Conftest exited with status ${LAST_RC} (expected non-zero on seeded non-compliant baseline)."

if [[ "${MODE}" == "live" ]]; then
    step "Running policy/audit.py (qwen4-35b-a3b explanations + command safety/syntax validator)"
    info "AUDIT ONLY: proposed commands are validated for safety and VyOS 1.5 / FRR syntax, and are NEVER applied automatically."
    run_cmd python3 policy/audit.py \
        --policy-dir policy \
        --configs configs/live/frr-core.json configs/live/vyos-r1.json configs/live/vyos-r2.json
else
    step "Showing saved audit report (policy/audit_report.md)"
    run_cmd cat policy/audit_report.md
fi

ok "Audit report generated at policy/audit_report.md and policy/audit_report.json (no router changes applied)."
