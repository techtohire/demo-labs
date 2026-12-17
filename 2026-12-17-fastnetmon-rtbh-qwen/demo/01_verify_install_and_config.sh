#!/usr/bin/env bash
# 01 — Verify pinned software versions, running services, and real lab config files.
# Never reads or displays ~/fn-lab/.env (only shows .env.example).

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

banner "01 — Verify Pinned Versions, Services, and Real Lab Configuration"

section "1. Detector Node (ci / 10.20.0.50) Pinned Versions & Services"
run_ci "dpkg-query -W -f='\${Package}=\${Version}\n' fastnetmon gobgpd"
run_ci "fastnetmon --version"
run_ci "gobgpd --version"
run_ci "gobgp --version"
run_ci "systemctl is-active fastnetmon gobgpd"
run_ci "systemctl status --no-pager --lines=4 fastnetmon gobgpd"

section "2. Real Router Versions (vyos-r1, frr-core, vyos-r2)"
run_vyos_r1 "/opt/vyatta/bin/vyatta-op-cmd-wrapper show version | head -n 5"
run_vyos_r1 "dpkg -s hsflowd | grep -E '^(Package|Version):'"
run_frr "sudo vtysh -c 'show version' | head -n 2"
run_vyos_r2 "/opt/vyatta/bin/vyatta-op-cmd-wrapper show version | head -n 5"

section "3. Detector Config Files (No Secrets)"
show_lab_file "detector/fastnetmon.conf" 1
echo ""
show_lab_file "detector/networks_list" 0
echo ""
show_lab_file "detector/networks_whitelist" 0
echo ""
show_lab_file "detector/gobgpd.conf" 0

section "4. Router Config Additions (sFlow Export, Victim IP, RTBH BGP Policy)"
show_lab_file "routers/vyos-r1-flow.cmds" 0
echo ""
show_lab_file "routers/vyos-r2-victim.cmds" 0
echo ""
show_lab_file "routers/frr-core-rtbh.conf" 0

section "5. Local LLM Client Environment Template (.env.example ONLY)"
info "Real credentials live in mode-600 ~/fn-lab/.env and are never displayed."
show_lab_file ".env.example" 0

echo ""
pass "01 complete: pinned versions, active services, and real config files verified."
