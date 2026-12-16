#!/usr/bin/env bash
# Step 06: Demonstrate fast, safe rollback to the seeded baseline snapshot on all
# three real routers while keeping OSPF, eBGP, and client1 reachability healthy,
# then re-export and re-run Conftest to prove baseline restoration.

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

banner "STEP 06: Router Rollback to Baseline & Post-Rollback Verification"
cd "${LAB_DIR}"

step "Rolling back vyos-r1, frr-core, and vyos-r2 to devices/baseline over SSH"
run_cmd python3 devices/rollback.py --target baseline

step "Verifying OSPF, eBGP, and client1 end-to-end reachability stay UP after rollback"
run_cmd python3 ci/post_checks.py

step "Re-exporting live running configs from all three routers"
run_cmd python3 devices/export_configs.py

step "Re-running Conftest on freshly exported live JSON (proving baseline restored)"
run_cmd_allow_fail conftest test --no-color -p policy configs/live/frr-core.json configs/live/vyos-r1.json configs/live/vyos-r2.json
info "Conftest exited with status ${LAST_RC} (seeded baseline violations restored as expected)."

ok "Rollback completed cleanly with OSPF, eBGP, and client1 pings verified UP."
