#!/usr/bin/env bash
# Step 1: Ticket 1 (CR-2026-101) — Good eBGP neighbor add on vyos-r1 -> SAFE -> approve -> commit -> post-checks PASS.
# Run inside ctrl at ~/copilot-lab:  bash demo/01_ticket1_bgp_add.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_demo_lib.sh
source "$SCRIPT_DIR/_demo_lib.sh"

require_ctrl_env

banner "01. TICKET 1 — GOOD eBGP NEIGHBOR ADD (vyos-r1 -> frr-r4)"

note "Reviewing plain-English change ticket CR-2026-101..."
run_cmd "cat copilot/tickets/ticket1_bgp_add.txt"

pause_step

note "Running AI Change Copilot (type 'y' at the human approval gate to commit)..."
run_cmd "$VENV_PY copilot/copilot.py --ticket copilot/tickets/ticket1_bgp_add.txt --bgp-wait 30 $*"

pause_step

note "Confirming live eBGP session state on frr-r4 (10.14.0.1 Established)..."
run_cmd "ssh -o StrictHostKeyChecking=no -o BatchMode=yes netops@10.10.0.14 'sudo vtysh -c \"show bgp summary\"'"

pass_msg "Ticket 1 workflow completed and new eBGP session verified."
