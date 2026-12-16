#!/usr/bin/env bash
# Step 02: Show the plain-English security baseline, run AI-assisted policy
# generation (qwen4-35b-a3b) with OPA as the judge (opa fmt / opa check / opa test),
# and enforce the explicit human approval gate before adopting the policies.
#
# Usage:
#   ./demo/02_policygen_and_opa.sh             # Run policy/policygen.py live (interactive approval gate)
#   ./demo/02_policygen_and_opa.sh --existing  # Show recorded rounds + verify policy/*.rego + human approval gate

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

MODE="live"
if [[ "${1:-}" == "--existing" ]]; then
    MODE="existing"
fi

banner "STEP 02: AI Policy Generation (OPA as the Judge + Human Approval)"
cd "${LAB_DIR}"

step "Pinned OPA & Conftest tool versions"
run_cmd opa version
run_cmd conftest --version

step "Plain-English network security baseline (docs/baseline.md)"
run_cmd cat docs/baseline.md

if [[ "${MODE}" == "live" ]]; then
    step "Running policy/policygen.py (qwen4-35b-a3b + opa fmt/check/test feedback loop)"
    info "Secrets are loaded from .env (mode 600) and redacted; policygen.py prompts for human approval before writing policy/."
    run_cmd python3 policy/policygen.py \
        --baseline docs/baseline.md \
        --samples configs/live/vyos-r1.json configs/live/frr-core.json configs/live/vyos-r2.json
else
    step "Recorded round-by-round policy generation summary (policy/policygen_log.json)"
    run_cmd jq '{model, opa_version, rounds_executed, succeeded, rounds: [.rounds[] | {round, latency_seconds: .llm.latency_seconds, total_tokens: .llm.total_tokens, opa_fmt: .checks.opa_fmt.passed, opa_check: .checks.opa_check.passed, opa_test_pass: .checks.opa_test.pass_count, errors_summary}]}' policy/policygen_log.json

    step "Verifying policy/*.rego with OPA (fmt, check, test -v)"
    run_cmd opa fmt --diff policy/router_baseline.rego policy/router_baseline_test.rego
    run_cmd opa check policy/router_baseline.rego policy/router_baseline_test.rego
    run_cmd opa test -v policy/router_baseline.rego policy/router_baseline_test.rego

    confirm_gate "Approve OPA-verified Rego policies (policy/router_baseline.rego & policy/router_baseline_test.rego) for the compliance gate?"
fi

step "Final OPA verification of approved policy files"
run_cmd opa fmt --diff policy/router_baseline.rego policy/router_baseline_test.rego
run_cmd opa check policy/router_baseline.rego policy/router_baseline_test.rego
run_cmd opa test -v policy/router_baseline.rego policy/router_baseline_test.rego

ok "OPA fmt, check, and unit tests PASSED on approved policies."
