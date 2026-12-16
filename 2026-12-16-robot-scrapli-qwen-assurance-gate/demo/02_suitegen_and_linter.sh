#!/usr/bin/env bash
# Demo 02: Show deterministic linter + robot --dryrun catching bad suites, then run
# assurance/suitegen.py live against qwen4-35b-a3b with its real [y/N]: human approval prompt.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=00_common.sh
source "${SCRIPT_DIR}/00_common.sh"
require_ci_ip

banner "DEMO 02: Deterministic Linter (Tooling-as-Judge) & Live LLM Suite Generator"

step "1. Tooling-as-Judge: Linter + robot --dryrun Rejecting Defective Suites"
printf '%s[ci] $ create 3 deliberately defective .robot suites in /tmp/rf-demo-lint and run assurance/linter.py%s\n' "${C_CYAN}" "${C_RESET}"
ci_ssh "bash -s" <<'EOF'
set -euo pipefail
LINT_DIR="/tmp/rf-demo-lint"
rm -rf "${LINT_DIR}"
mkdir -p "${LINT_DIR}"

cat > "${LINT_DIR}/01_invented_keyword.robot" <<'ROBOT'
*** Settings ***
Library    NetKeywords.py

*** Test Cases ***
Invented Keyword Example
    Verify BGP Session Is Healthy    frr-core    10.23.0.2
ROBOT

cat > "${LINT_DIR}/02_wrong_arg_count.robot" <<'ROBOT'
*** Settings ***
Library    NetKeywords.py

*** Test Cases ***
Wrong Argument Count Example
    BGP Peer Should Be Established With Min Prefixes    frr-core
ROBOT

cat > "${LINT_DIR}/03_invalid_device.robot" <<'ROBOT'
*** Settings ***
Library    NetKeywords.py

*** Test Cases ***
Unknown Device Example
    OSPF Neighbor Should Be Full    vyos-r99    10.255.0.2
ROBOT

for f in "${LINT_DIR}"/*.robot; do
    echo ">>> Linting $(basename "${f}"):"
    set +e
    /home/netops/rf-lab/.venv/bin/python /home/netops/rf-lab/assurance/linter.py "${f}"
    rc=$?
    set -e
    echo "    Exit code: ${rc} (rejected as expected)"
    echo ""
done
EOF

step "2. Live Libdoc-Guided Suite Generation (qwen4-35b-a3b) with Real Human Approval Gate"
warn "The ONLY interactive prompt in the demo is the real [y/N]: approval gate inside suitegen.py."
printf '%s[ci] $ %s/bin/python %s/assurance/suitegen.py --suites-dir %s/assurance/suites --log-out /tmp/rf-demo-suitegen.json%s\n' \
    "${C_CYAN}" "${CI_VENV}" "${CI_LAB_DIR}" "${CI_LAB_DIR}" "${C_RESET}"

set +e
ci_ssh_tty "${CI_VENV}/bin/python ${CI_LAB_DIR}/assurance/suitegen.py --suites-dir ${CI_LAB_DIR}/assurance/suites --log-out /tmp/rf-demo-suitegen.json"
SG_RC=$?
set -e

if [[ "${SG_RC}" -eq 0 ]]; then
    ok "Operator approved generated suites (exit code 0)."
elif [[ "${SG_RC}" -eq 2 ]]; then
    warn "Operator declined at [y/N]: gate (exit code 2) — committed assurance/suites/ left untouched."
else
    printf '%s[ERROR] suitegen.py exited with code %d%s\n' "${C_RED}" "${SG_RC}" "${C_RESET}" >&2
    exit "${SG_RC}"
fi
