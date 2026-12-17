#!/usr/bin/env bash
# 04 — Poll for automatic FastNetMon unban, GoBGP withdrawal, and victim reachability recovery.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

RECOVERY_TIMEOUT="${RECOVERY_TIMEOUT:-105}"
FNM_EVENTS_FILE="/var/log/fastnetmon_rtbh/events.jsonl"

banner "04 — Auto-Unban, BGP Route Withdrawal, and Victim Recovery"

section "1. Waiting for FastNetMon Auto-Unban & GoBGP Withdrawal (max ${RECOVERY_TIMEOUT}s)"
START_EPOCH="$(epoch_now)"
DEADLINE=$(( START_EPOCH + RECOVERY_TIMEOUT ))
NEXT_TICK=0
RECOVERED=0

while [ "$(epoch_now)" -le "$DEADLINE" ]; do
  ELAPSED=$(( $(epoch_now) - START_EPOCH ))
  RIB_OUT="$(q_ci "gobgp global rib -a ipv4" 2>/dev/null || true)"
  LAST_ACTION="$(q_ci "if [ -f '${FNM_EVENTS_FILE}' ]; then tail -n 1 '${FNM_EVENTS_FILE}'; fi" 2>/dev/null || true)"
  if ! printf "%s\n" "$RIB_OUT" | grep -q "${VICTIM_IP}/32" \
     && printf "%s\n" "$LAST_ACTION" | grep -Eq "\"action\": *\"unban\""; then
    RECOVERED=1
    pass "Prefix ${VICTIM_IP}/32 withdrawn and unban logged after ${ELAPSED}s wait."
    break
  fi
  if [ "$ELAPSED" -ge "$NEXT_TICK" ]; then
    info "Waiting for FastNetMon ban_time expiry... (${ELAPSED}s / ${RECOVERY_TIMEOUT}s)"
    NEXT_TICK=$(( ELAPSED + 5 ))
  fi
  sleep 1
done

if [ "$RECOVERED" -ne 1 ]; then
  fail "Timed out after ${RECOVERY_TIMEOUT}s waiting for ${VICTIM_IP}/32 unban and withdrawal."
  exit 1
fi

# Brief settle for FRR FIB convergence
sleep 2

section "2. Verify Unban Event and Empty GoBGP RIB (ci)"
run_ci "tail -n 4 ${FNM_EVENTS_FILE}"
run_ci "gobgp global rib -a ipv4"

section "3. Verify Blackhole Route Removed on frr-core"
run_frr "sudo vtysh -c 'show bgp ipv4 unicast ${VICTIM_IP}/32'"
echo_cmd "frr-core" "sudo vtysh -c 'show ip route ${VICTIM_IP}'"
FRR_ROUTE="$(q_frr "sudo vtysh -c 'show ip route ${VICTIM_IP}'")"
printf "%s\n" "$FRR_ROUTE"
run_frr "ip route get ${VICTIM_IP}"

if ! printf "%s\n" "$FRR_ROUTE" | grep -q "10.23.0.2"; then
  fail "Expected ${VICTIM_IP} to be restored via 10.23.0.2 on frr-core."
  exit 1
fi

section "4. Data-Plane Recovery Check from client1"
run_client1 "ping -c 3 -W 1 ${VICTIM_IP}"

echo ""
pass "04 complete: blackhole withdrawn and ${VICTIM_IP} reachability restored (0% loss)."
