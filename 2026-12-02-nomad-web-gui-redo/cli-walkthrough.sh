#!/usr/bin/env bash
# Dry-run by default (EXECUTE=0). Set EXECUTE=1 to run each Nomad CLI step live.
set -euo pipefail

EXECUTE="${EXECUTE:-0}"
JOB_FILE="${JOB_FILE:-$(dirname "$0")/web-service.nomad.hcl}"

run_step() {
  local desc="$1"
  local cmd="$2"
  echo ""
  echo "### ${desc}"
  echo "+ ${cmd}"
  if [ "${EXECUTE}" = "1" ]; then
    eval "${cmd}"
  else
    echo "  [dry-run: set EXECUTE=1 to execute]"
  fi
}

echo "Nomad CLI Walkthrough (EXECUTE=${EXECUTE})"
run_step "1. Validate the declarative HCL job file" "nomad job validate '${JOB_FILE}'"
run_step "2. Plan the initial deployment (count = 1)" "nomad job plan '${JOB_FILE}' || true"
run_step "3. Submit the web-service job" "nomad job run '${JOB_FILE}'"
run_step "4. Check running allocations" "nomad job allocs web-service"
run_step "5. Scale web-service from 1 to 3 instances" "nomad job scale web-service web 3"
run_step "6. Inspect client pool and allocations" "nomad node status && nomad job allocs web-service"
run_step "7. Stop one allocation and watch Nomad auto-replace it" "ALLOC_ID=\$(nomad job allocs -json web-service | jq -r '[.[] | select(.ClientStatus==\"running\")][0].ID') && nomad alloc stop \"\${ALLOC_ID}\" && sleep 4 && nomad job allocs web-service"
run_step "8. Read logs from a running allocation" "ALLOC_ID=\$(nomad job allocs -json web-service | jq -r '[.[] | select(.ClientStatus==\"running\")][0].ID') && nomad alloc logs \"\${ALLOC_ID}\" http-app"
run_step "9. Stop the job (desired count = 0)" "nomad job stop web-service"
