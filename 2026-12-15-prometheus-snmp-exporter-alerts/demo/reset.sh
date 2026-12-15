#!/usr/bin/env bash
set -euo pipefail

# Reset the lab to a clean state ready for a full replay from scratch.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

show_run() {
  printf '\n$ %s\n' "$*"
  "$@"
}

show_run docker compose down -v --remove-orphans
show_run rm -f snmp_exporter/snmp.yml
show_run rm -rf generator/mibs
show_run python3 sim/set-state.py reset

printf '\nLab reset complete. Ready to replay from demo/01-preflight-and-walk.sh.\n'
