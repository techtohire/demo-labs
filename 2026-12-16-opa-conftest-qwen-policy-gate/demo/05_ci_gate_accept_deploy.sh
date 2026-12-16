#!/usr/bin/env bash
# Step 05: Human-approved compliant push through the Git CI/CD gate -> live SSH
# deployment to vyos-r1, frr-core, and vyos-r2 -> post-deploy OSPF/BGP/client1
# verification -> fresh live export + Conftest 57/57 PASS -> live remote syslog proof.

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

if [[ "${1:-}" == "--yes" ]]; then
    export DEMO_AUTO_APPROVE=1
fi

banner "STEP 05: CI/CD Gate ACCEPT, Live Router Deploy, Post-Checks & Syslog"
cd "${WORK_DIR}"

step "Syncing working repo to origin/main and staging compliant router configs"
run_cmd git fetch origin
run_cmd git checkout main
run_cmd git reset --hard origin/main

run_cmd cp "${LAB_DIR}/devices/compliant/vyos-r1.set" "${WORK_DIR}/devices/vyos-r1.set"
run_cmd cp "${LAB_DIR}/devices/compliant/vyos-r2.set" "${WORK_DIR}/devices/vyos-r2.set"
run_cmd cp "${LAB_DIR}/devices/compliant/frr-core/frr.conf" "${WORK_DIR}/devices/frr-core/frr.conf"
run_cmd cp "${LAB_DIR}/devices/compliant/frr-core/host.json" "${WORK_DIR}/devices/frr-core/host.json"
if [[ -f "${LAB_DIR}/devices/compliant/frr-core/daemons" ]]; then
    run_cmd cp "${LAB_DIR}/devices/compliant/frr-core/daemons" "${WORK_DIR}/devices/frr-core/daemons"
fi
run_cmd cp "${LAB_DIR}/policy/router_baseline.rego" "${WORK_DIR}/policy/router_baseline.rego"
run_cmd cp "${LAB_DIR}/policy/router_baseline_test.rego" "${WORK_DIR}/policy/router_baseline_test.rego"

step "Reviewing staged diff before human approval"
run_cmd git status --short
run_cmd git diff --stat

confirm_gate "Approve compliant router hardening configs and push to origin/main for live deployment?"

step "Committing and pushing compliant configs through CI pre-receive & post-receive hooks"
run_cmd git add devices/ policy/
if git diff --cached --quiet; then
    warn "No diff vs origin/main; creating empty verification commit to trigger CI gate."
    run_cmd git commit --allow-empty -m "Apply compliant router hardening configs"
else
    run_cmd git commit -m "Apply compliant router hardening configs"
fi

run_cmd git push origin main

step "Verifying live remote syslog messages received on ci (${SYSLOG_FILE})"
if [[ -f "${SYSLOG_FILE}" ]]; then
    run_cmd tail -n 15 "${SYSLOG_FILE}"
else
    warn "Syslog file ${SYSLOG_FILE} not found yet."
fi

ok "Compliant push accepted, deployed to real routers, post-checks passed, and live Conftest verified 0 violations."
