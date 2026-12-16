#!/usr/bin/env bash
# Step 2: Ticket 2 (CR-2026-102) — Risky change on vyos-r1 -> RISKY -> reject -> discard -> zero disruption.
# Run inside ctrl at ~/copilot-lab:  bash demo/02_ticket2_risky.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_demo_lib.sh
source "$SCRIPT_DIR/_demo_lib.sh"

require_ctrl_env

banner "02. TICKET 2 — RISKY CHANGE CAUGHT AT DIFF REVIEW (vyos-r1)"

note "Reviewing plain-English change ticket CR-2026-102..."
run_cmd "cat copilot/tickets/ticket2_risky.txt"

pause_step

note "Running AI Change Copilot (type 'n' at the human approval gate to reject and discard)..."
run_cmd "$VENV_PY copilot/copilot.py --ticket copilot/tickets/ticket2_risky.txt $*"

pause_step

note "Verifying vyos-r1 management interface (eth0) and baseline eBGP peer (10.13.0.2) remain untouched..."
run_cmd "$VENV_PY devices/check_napalm.py --read-only --device vyos-r1"

pass_msg "Ticket 2 risky change was blocked before commit; vyos-r1 remained healthy."
