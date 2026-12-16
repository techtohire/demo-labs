#!/usr/bin/env bash
# Step 3: Ticket 3 (CR-2026-103) — Passes review SAFE -> approve -> commit -> post-check FAILS -> automatic NAPALM rollback.
# Run inside ctrl at ~/copilot-lab:  bash demo/03_ticket3_rollback.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_demo_lib.sh
source "$SCRIPT_DIR/_demo_lib.sh"

require_ctrl_env

banner "03. TICKET 3 — POST-CHECK FAILURE & AUTOMATIC ROLLBACK (vyos-r2)"

note "Reviewing plain-English change ticket CR-2026-103..."
run_cmd "cat copilot/tickets/ticket3_rollback.txt"

pause_step

note "Running AI Change Copilot (type 'y' at the human approval gate; post-checks will fail and trigger automatic rollback)..."
run_cmd "$VENV_PY copilot/copilot.py --ticket copilot/tickets/ticket3_rollback.txt --bgp-wait 20 $*"

pause_step

note "Verifying vyos-r2 returned to clean baseline (10.24.0.2 UP, 10.23.0.2 absent)..."
run_cmd "$VENV_PY devices/check_napalm.py --read-only --device vyos-r2"

pass_msg "Ticket 3 automatic rollback verified; vyos-r2 cleanly restored to baseline."
