#!/usr/bin/env bash
set -euo pipefail

# Light-theme terminal palette (dark foregrounds only; no dark backgrounds)
C_BLUE='\033[0;34m'
C_GREEN='\033[0;32m'
C_RED='\033[0;31m'
C_BOLD='\033[1m'
C_RESET='\033[0m'

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$LAB_DIR"

run_cmd() {
    printf '%b$ %s%b\n' "$C_BOLD" "$*" "$C_RESET"
    "$@"
}

printf '%b=== Demo 03: Live Read-Only NetOps Health Check & Scorecard ===%b\n' "$C_BLUE" "$C_RESET"
printf 'Collects live show outputs from vyos-r1, frr-core, and vyos-r2 and grades the model JSON verdict.\n\n'

cmd=(python3 -m client.netops_ask)
if [[ $# -gt 0 ]]; then
    cmd+=("$@")
fi

if run_cmd "${cmd[@]}"; then
    printf '\n%b=== Demo 03 complete (PASS) ===%b\n' "$C_GREEN" "$C_RESET"
else
    status=$?
    printf '\n%b=== Demo 03 failed (exit %d) ===%b\n' "$C_RED" "$status" "$C_RESET" >&2
    exit "$status"
fi
