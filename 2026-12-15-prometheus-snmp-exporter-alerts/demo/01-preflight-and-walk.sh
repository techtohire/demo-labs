#!/usr/bin/env bash
set -euo pipefail

# Step 1: Preflight check, start simulated edge-rtr1 SNMP agent, and walk IF-MIB & BGP4-MIB.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

show_run() {
  printf '\n$ %s\n' "$*"
  "$@"
}

show_run python3 sim/set-state.py reset
show_run python3 sim/set-state.py show
show_run docker compose up -d --build snmp-sim

printf '\nWaiting for snmp-sim healthcheck...\n'
for _ in $(seq 1 30); do
  status="$(docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q snmp-sim)" 2>/dev/null || echo starting)"
  if [ "${status}" = "healthy" ]; then
    break
  fi
  sleep 1
done

show_run docker compose ps snmp-sim
show_run docker compose exec -T snmp-sim snmpget -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.1.1.0 1.3.6.1.2.1.1.5.0
show_run docker compose exec -T snmp-sim snmpwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.2.2.1.2
show_run docker compose exec -T snmp-sim snmpwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.2.2.1.7
show_run docker compose exec -T snmp-sim snmpwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.2.2.1.8
show_run docker compose exec -T snmp-sim snmpwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.31.1.1.1
show_run docker compose exec -T snmp-sim snmpbulkwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.15.3.1
