#!/usr/bin/env bash
# 03 — Launch bounded in-topology UDP flood, observe live FastNetMon detection + GoBGP RTBH,
# verify surgical /32 drop on frr-core, and save clean raw evidence for 05_incident_ai.sh.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

ATTACK_PORT="${ATTACK_PORT:-9999}"
ATTACK_DURATION="${ATTACK_DURATION:-15}"
ATTACK_PAYLOAD_BYTES="${ATTACK_PAYLOAD_BYTES:-1200}"
ATTACK_RATE_PPS="${ATTACK_RATE_PPS:-2000}"
DETECT_TIMEOUT="${DETECT_TIMEOUT:-30}"

FNM_EVENTS_FILE="/var/log/fastnetmon_rtbh/events.jsonl"
FNM_ATTACK_FILE="/var/log/fastnetmon_rtbh/latest_attack.txt"

ATTACK_PID=""
cleanup_bg() {
  if [ -n "$ATTACK_PID" ] && kill -0 "$ATTACK_PID" 2>/dev/null; then
    kill "$ATTACK_PID" 2>/dev/null || true
    wait "$ATTACK_PID" 2>/dev/null || true
  fi
}
trap cleanup_bg EXIT

banner "03 — Bounded Lab Attack, FastNetMon Detection, and Live GoBGP RTBH"

section "Lab-Only Safety Scope"
info "Target: RFC 5737 TEST-NET-2 lab-only address ${VICTIM_IP} inside local GNS3 topology."
info "Traffic generator (udp_flood.py) enforces hardcoded 198.51.100.0/24 + 30s max cap."
info "This burst auto-stops after ${ATTACK_DURATION} seconds. No external systems are targeted."

# Preserve ping_baseline.txt if 02_baseline.sh just ran; clear previous attack artifacts
mkdir -p "$DEMO_EVIDENCE_DIR"
rm -f "${DEMO_EVIDENCE_DIR}/attack_details.txt" \
      "${DEMO_EVIDENCE_DIR}/fastnetmon_events.jsonl" \
      "${DEMO_EVIDENCE_DIR}/gobgp_rib.txt" \
      "${DEMO_EVIDENCE_DIR}/frr_bgp_route.txt" \
      "${DEMO_EVIDENCE_DIR}/frr_ip_route.txt" \
      "${DEMO_EVIDENCE_DIR}/kernel_route.txt" \
      "${DEMO_EVIDENCE_DIR}/ping_mitigated.txt" \
      "${DEMO_EVIDENCE_DIR}/attack_generator_output.txt"

section "1. Record Baseline Event Count and Launch Bounded ${ATTACK_DURATION}s UDP Flood"
PREV_EVENTS_LINES="$(q_ci "if [ -f '${FNM_EVENTS_FILE}' ]; then wc -l < '${FNM_EVENTS_FILE}'; else echo 0; fi")"
info "Baseline lines in ${FNM_EVENTS_FILE}: ${PREV_EVENTS_LINES}"

FLOOD_CMD="python3 /home/netops/udp_flood.py --target ${VICTIM_IP} --port ${ATTACK_PORT} --duration ${ATTACK_DURATION} --payload-bytes ${ATTACK_PAYLOAD_BYTES} --rate-pps ${ATTACK_RATE_PPS}"
echo_cmd "client1" "${FLOOD_CMD}  # background, auto-stops in ${ATTACK_DURATION}s"
ATTACK_START_EPOCH="$(epoch_now)"
CMD_TIMEOUT=35 q_client1 "$FLOOD_CMD" > "${DEMO_EVIDENCE_DIR}/attack_generator_output.txt" 2>&1 &
ATTACK_PID=$!

section "2. Polling for Live FastNetMon Ban & GoBGP RTBH Announcement (max ${DETECT_TIMEOUT}s)"
DETECTED=0
DEADLINE=$(( ATTACK_START_EPOCH + DETECT_TIMEOUT ))
while [ "$(epoch_now)" -le "$DEADLINE" ]; do
  NEW_EVENTS="$(q_ci "if [ -f '${FNM_EVENTS_FILE}' ]; then tail -n +$((PREV_EVENTS_LINES + 1)) '${FNM_EVENTS_FILE}'; fi" 2>/dev/null || true)"
  RIB_OUT="$(q_ci "gobgp global rib -a ipv4" 2>/dev/null || true)"
  if printf "%s\n" "$NEW_EVENTS" | grep -Eq "\"ip\": *\"${VICTIM_IP}\".*\"action\": *\"ban\"" \
     && printf "%s\n" "$RIB_OUT" | grep -q "${VICTIM_IP}/32" \
     && q_ci "test -s '${FNM_ATTACK_FILE}'" 2>/dev/null; then
    DETECTED=1
    DETECT_ELAPSED=$(( $(epoch_now) - ATTACK_START_EPOCH ))
    pass "FastNetMon ban + GoBGP ${VICTIM_IP}/32 announcement observed in ${DETECT_ELAPSED}s!"
    break
  fi
  sleep 1
done

if [ "$DETECTED" -ne 1 ]; then
  wait "$ATTACK_PID" 2>/dev/null || true
  ATTACK_PID=""
  if [ -s "${DEMO_EVIDENCE_DIR}/attack_generator_output.txt" ]; then
    cat "${DEMO_EVIDENCE_DIR}/attack_generator_output.txt"
  fi
  fail "Timed out after ${DETECT_TIMEOUT}s waiting for FastNetMon ban and GoBGP RTBH announcement."
  exit 1
fi

# Brief settle for FRR FIB installation
sleep 2

section "3. FastNetMon Ban Event and Raw Attack Details (ci)"
run_ci "tail -n 3 ${FNM_EVENTS_FILE}"
echo_cmd "ci" "head -n 35 ${FNM_ATTACK_FILE}"
q_ci "head -n 35 ${FNM_ATTACK_FILE}"
echo_cmd "ci" "tail -n 10 ${FNM_ATTACK_FILE}"
q_ci "tail -n 10 ${FNM_ATTACK_FILE}"

q_ci "cat ${FNM_ATTACK_FILE}" > "${DEMO_EVIDENCE_DIR}/attack_details.txt"
q_ci "cat ${FNM_EVENTS_FILE}" > "${DEMO_EVIDENCE_DIR}/fastnetmon_events.jsonl"

section "4. GoBGP RTBH Announcement (ci) and Router Mitigation (frr-core)"
echo_cmd "ci" "gobgp global rib -a ipv4"
{
  echo "=== ci: gobgp global rib -a ipv4 (UTC: $(utc_now)) ==="
  q_ci "gobgp global rib -a ipv4"
} | tee "${DEMO_EVIDENCE_DIR}/gobgp_rib.txt"

echo_cmd "frr-core" "sudo vtysh -c 'show bgp ipv4 unicast ${VICTIM_IP}/32'"
q_frr "sudo vtysh -c 'show bgp ipv4 unicast ${VICTIM_IP}/32'" | tee "${DEMO_EVIDENCE_DIR}/frr_bgp_route.txt"

echo_cmd "frr-core" "sudo vtysh -c 'show ip route ${VICTIM_IP}'"
q_frr "sudo vtysh -c 'show ip route ${VICTIM_IP}'" | tee "${DEMO_EVIDENCE_DIR}/frr_ip_route.txt"

echo_cmd "frr-core" "ip route show ${VICTIM_IP}; ip route get ${VICTIM_IP}"
{
  echo "=== frr-core: ip route show ${VICTIM_IP} (UTC: $(utc_now)) ==="
  q_frr "ip route show ${VICTIM_IP}"
  echo ""
  echo "=== frr-core: ip route get ${VICTIM_IP} ==="
  q_frr "ip route get ${VICTIM_IP} 2>&1 || true"
} | tee "${DEMO_EVIDENCE_DIR}/kernel_route.txt"

section "5. Data-Plane Proof from client1: Victim Blocked, Canary Unaffected"
echo_cmd "client1" "ping -c 3 -W 1 ${VICTIM_IP}"
set +e
PING_VICTIM_OUT="$(q_client1 "ping -c 3 -W 1 ${VICTIM_IP}" 2>&1)"
PING_VICTIM_RC=$?
set -e
printf "%s\n" "$PING_VICTIM_OUT"

echo_cmd "client1" "ping -c 2 -W 1 ${CANARY_IP}"
set +e
PING_CANARY_OUT="$(q_client1 "ping -c 2 -W 1 ${CANARY_IP}" 2>&1)"
PING_CANARY_RC=$?
set -e
printf "%s\n" "$PING_CANARY_OUT"

{
  echo "=== Mitigated Ping (UTC: $(utc_now)) ==="
  echo "--- client1 -> victim (${VICTIM_IP}) [rc=${PING_VICTIM_RC}] ---"
  printf "%s\n" "$PING_VICTIM_OUT"
  echo ""
  echo "--- client1 -> canary (${CANARY_IP}) [rc=${PING_CANARY_RC}] ---"
  printf "%s\n" "$PING_CANARY_OUT"
} > "${DEMO_EVIDENCE_DIR}/ping_mitigated.txt"

section "6. Wait for Bounded ${ATTACK_DURATION}s Flood Generator to Finish Cleanly"
wait "$ATTACK_PID" || true
ATTACK_PID=""
cat "${DEMO_EVIDENCE_DIR}/attack_generator_output.txt"

if [ "$PING_VICTIM_RC" -eq 0 ]; then
  fail "Victim ${VICTIM_IP} still responded to ping during RTBH mitigation!"
  exit 1
fi
if [ "$PING_CANARY_RC" -ne 0 ]; then
  fail "Canary ${CANARY_IP} failed ping during RTBH mitigation!"
  exit 1
fi

echo ""
pass "03 complete: ${VICTIM_IP}/32 blackholed (100% loss), canary ${CANARY_IP} unaffected (0% loss)."
info "Captured live evidence bundle saved to ~/fn-lab/demo/last_run_evidence/ for step 05."
