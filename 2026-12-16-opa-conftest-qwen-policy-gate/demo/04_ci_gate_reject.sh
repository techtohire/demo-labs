#!/usr/bin/env bash
# Step 04: Prove the Git pre-receive CI/CD compliance gate REJECTS a partially
# remediated (still non-compliant) config push before it can reach the routers.

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

banner "STEP 04: CI/CD Git Pre-Receive Gate — Non-Compliant Push REJECTED"
cd "${WORK_DIR}"

step "Ensuring operator working repo matches origin/main"
run_cmd git fetch origin
run_cmd git checkout main
run_cmd git reset --hard origin/main

step "Staging partially remediated candidate configs (devices/noncompliant_candidate)"
info "Candidate fixes syslog/NTP/HTTP API and BGP description/max-prefix, but still leaves:"
info "  - frr-core: missing BGP neighbor password"
info "  - vyos-r1: unrestricted SSH listen-address + WAN input default-action accept"
info "  - vyos-r2: missing BGP neighbor password + WAN input default-action accept"

run_cmd cp "${LAB_DIR}/devices/noncompliant_candidate/vyos-r1.set" "${WORK_DIR}/devices/vyos-r1.set"
run_cmd cp "${LAB_DIR}/devices/noncompliant_candidate/vyos-r2.set" "${WORK_DIR}/devices/vyos-r2.set"
run_cmd cp "${LAB_DIR}/devices/noncompliant_candidate/frr-core/frr.conf" "${WORK_DIR}/devices/frr-core/frr.conf"
run_cmd cp "${LAB_DIR}/devices/noncompliant_candidate/frr-core/host.json" "${WORK_DIR}/devices/frr-core/host.json"
if [[ -f "${LAB_DIR}/devices/noncompliant_candidate/frr-core/daemons" ]]; then
    run_cmd cp "${LAB_DIR}/devices/noncompliant_candidate/frr-core/daemons" "${WORK_DIR}/devices/frr-core/daemons"
fi

run_cmd git status --short
run_cmd git add devices/
run_cmd git commit -m "Candidate config update (partially remediated)"

step "Pushing candidate commit to origin/main (expecting pre-receive REJECTION)"
run_cmd_allow_fail git push origin main

if [[ "${LAST_RC}" -eq 0 ]]; then
    warn "UNEXPECTED: Non-compliant push was accepted!"
    exit 1
fi

ok "CI pre-receive gate REJECTED the non-compliant push (git push exit ${LAST_RC}); live routers untouched."

step "Cleaning up rejected local commit in working tree"
run_cmd git reset --hard origin/main
ok "Working tree reset cleanly to origin/main."
