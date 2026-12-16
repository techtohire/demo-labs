#!/usr/bin/env bash
# Step 4: Cleanly reset vyos-r1 and vyos-r2 back to baseline configuration for repeat runs.
# Run inside ctrl at ~/copilot-lab:  bash demo/04_reset_baseline.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_demo_lib.sh
source "$SCRIPT_DIR/_demo_lib.sh"

require_ctrl_env

banner "04. RESET ROUTERS TO CLEAN BASELINE"

note "Re-applying baseline VyOS configs and verifying OSPF + baseline eBGP..."
run_cmd "$VENV_PY devices/apply_configs.py --vyos-only"

pause_step

note "Verifying NAPALM read-only checks on vyos-r1 and vyos-r2..."
run_cmd "$VENV_PY devices/check_napalm.py --read-only"

pass_msg "Routers cleanly reset to baseline and ready for another run."
