#!/usr/bin/env bash
# Demo 03: Run the approved Robot Framework + Scrapli assurance suites against the live lab.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=00_common.sh
source "${SCRIPT_DIR}/00_common.sh"
require_ci_ip

banner "DEMO 03: Baseline Live Robot Framework + Scrapli Assurance Run"

step "1. Executing All 3 Suites (23 Live Checks across vyos-r1, frr-core, vyos-r2, client1)"
ci_run "rm -rf /tmp/rf-demo-baseline && ${CI_VENV}/bin/robot --consolecolors off --consolewidth 100 --pythonpath ${CI_LAB_DIR}/assurance --outputdir /tmp/rf-demo-baseline ${CI_LAB_DIR}/assurance/suites"

step "2. Copying Light-Theme HTML Reports Locally for Browser Inspection"
mkdir -p "${DEMO_REPORTS_DIR}/baseline"
for f in output.xml report.html log.html; do
    ci_scp_from "/tmp/rf-demo-baseline/${f}" "${DEMO_REPORTS_DIR}/baseline/${f}"
done

ok "Baseline assurance passed (23/23)."
printf '%sReport (demo-lab): %s/baseline/report.html%s\n' "${C_BLUE}" "${DEMO_REPORTS_DIR}" "${C_RESET}"
printf '%sLog    (demo-lab): %s/baseline/log.html%s\n' "${C_BLUE}" "${DEMO_REPORTS_DIR}" "${C_RESET}"
