#!/usr/bin/env bash
# Demo Step 05: Verify Beacon Containment via VyOS Counters + Fresh Zeek Logs, Then Roll Back.
# Run on demo-lab or directly on sensor: bash ~/rita-lab/demo/05_verify_and_rollback.sh

set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_demo.sh
source "${SCRIPT_DIR}/lib_demo.sh"

RULE_NUM="${RULE_NUM:-100}"
WINDOW="${WINDOW:-50}"

banner "Step 05: Containment Verification (Zeek + VyOS Counters) & Rollback"

step "1. Show active VyOS 1.5 firewall rule ${RULE_NUM} and packet counters on vyos-r1"
run_on_sensor '~/rita-lab/.venv/bin/python ~/rita-lab/triage/triage.py show-fw'

step "2. Verify beacon is blocked in fresh Zeek logs (${WINDOW}s window) while normal + benign periodic traffic succeed"
run_on_sensor "~/rita-lab/.venv/bin/python ~/rita-lab/triage/triage.py verify --rule ${RULE_NUM} --window ${WINDOW}"

step "3. Run direct live HTTP probes from wkstn1 and wkstn2 while rule ${RULE_NUM} is active"
run_on_sensor '
  b=$(ssh -o BatchMode=yes -o StrictHostKeyChecking=no netops@10.20.0.10 "curl -s --max-time 3 -o /dev/null -w %{http_code} http://cdn-sync.telemetry-lab.example:8080/api/v1/checkin?host=demo&seq=999 || echo BLOCKED")
  p=$(ssh -o BatchMode=yes -o StrictHostKeyChecking=no netops@10.20.0.10 "curl -s --max-time 3 -o /dev/null -w %{http_code} http://portal.corp-lab.example/")
  u=$(ssh -o BatchMode=yes -o StrictHostKeyChecking=no netops@10.20.0.20 "curl -s --max-time 3 -o /dev/null -w %{http_code} http://updates.corp-lab.example/dists/noble/InRelease")
  printf "  wkstn1 -> 198.51.100.10:8080 (beacon)          = %s\n" "$b"
  printf "  wkstn1 -> 198.51.100.20:80   (normal portal)   = %s\n" "$p"
  printf "  wkstn2 -> 198.51.100.30:80   (benign periodic) = %s\n" "$u"
'

step "4. Roll back containment rule ${RULE_NUM} on vyos-r1 and verify connectivity restores"
run_on_sensor "~/rita-lab/.venv/bin/python ~/rita-lab/triage/triage.py rollback --rule ${RULE_NUM} --verify-restore --window 35"

step "5. Confirm baseline VyOS 1.5 firewall is restored (only rule 10 + default accept)"
run_on_sensor '~/rita-lab/.venv/bin/python ~/rita-lab/triage/triage.py show-fw'

note "Step 05 complete. Containment verified and cleanly rolled back to baseline."
