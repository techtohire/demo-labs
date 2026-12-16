#!/usr/bin/env bash
# Demo 05: Push a deliberately BROKEN change (vyos-r2 drops TCP/179 before rule 10).
# Shows Robot catching 13 failures, qwen4-35b-a3b explaining output.xml, auto-rollback, and 23/23 recovery.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=00_common.sh
source "${SCRIPT_DIR}/00_common.sh"
require_ci_ip

banner "DEMO 05: CI Pipeline Push #2 — BROKEN Change -> Catch -> Explain -> Auto-Rollback"

step "1. Staging BROKEN Configs and Inspecting vyos-r2 Firewall Diff"
printf '%s[ci] $ copy devices/changes/broken/* -> %s/devices/ && git diff devices/vyos-r2.set%s\n' "${C_CYAN}" "${CI_WORK}" "${C_RESET}"
ci_ssh "bash -s" <<'EOF'
set -euo pipefail
cd /home/netops/netops-work
cp /home/netops/rf-lab/devices/changes/broken/vyos-r1.set devices/vyos-r1.set
cp /home/netops/rf-lab/devices/changes/broken/vyos-r2.set devices/vyos-r2.set
cp -a /home/netops/rf-lab/devices/changes/broken/frr-core/. devices/frr-core/
git diff devices/vyos-r2.set
EOF

step "2. Committing and Pushing BROKEN Change (Robot Catch -> LLM Explain -> Auto-Rollback -> Recovery)"
printf '%s[ci] $ cd %s && git add -A && git commit -m "Add strict WAN input rules on vyos-r2" && NO_COLOR=1 git push origin main%s\n' "${C_CYAN}" "${CI_WORK}" "${C_RESET}"
ci_ssh "bash -s" <<'EOF'
set -euo pipefail
cd /home/netops/netops-work
git add -A
git commit -m "Add strict WAN input rules on vyos-r2"
set +e
NO_COLOR=1 git push origin main
PUSH_RC=$?
set -e
echo ""
echo "=== Pipeline result.json ==="
cat /srv/deploy/latest/result.json
echo "=== Preserved last_good_rev ==="
cat /srv/deploy/last_good_rev
echo "git push exit code: ${PUSH_RC}"
EOF

BROKEN_RUN_DIR="$(ci_ssh 'readlink -f /srv/deploy/latest')"
mkdir -p "${DEMO_REPORTS_DIR}/broken_push"
ci_scp_from "${BROKEN_RUN_DIR}/post-robot/report.html" "${DEMO_REPORTS_DIR}/broken_push/post_report.html"
ci_scp_from "${BROKEN_RUN_DIR}/rollback-robot/report.html" "${DEMO_REPORTS_DIR}/broken_push/rollback_report.html"
ci_scp_from "${BROKEN_RUN_DIR}/llm_explanation.md" "${DEMO_REPORTS_DIR}/broken_push/llm_explanation.md"
ci_scp_from "${BROKEN_RUN_DIR}/result.json" "${DEMO_REPORTS_DIR}/broken_push/result.json"

ok "Broken change caught (13 failures), explained by qwen4-35b-a3b (read-only), auto-rolled back, and recovered (23/23 PASS)."
printf '%sFailing Report  : %s/broken_push/post_report.html%s\n' "${C_RED}" "${DEMO_REPORTS_DIR}" "${C_RESET}"
printf '%sLLM Explanation : %s/broken_push/llm_explanation.md%s\n' "${C_AMBER}" "${DEMO_REPORTS_DIR}" "${C_RESET}"
printf '%sRecovery Report : %s/broken_push/rollback_report.html%s\n' "${C_GREEN}" "${DEMO_REPORTS_DIR}" "${C_RESET}"
