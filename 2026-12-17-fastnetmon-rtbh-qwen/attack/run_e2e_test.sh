#!/usr/bin/env bash
# Full live End-to-End proof for FastNetMon Community + GoBGP RTBH lab.
# Runs ONLY inside the local GNS3 topology against RFC 5737 victim 198.51.100.100.
set -euo pipefail

CI_IP="${CI_IP:-192.168.122.66}"
CLIENT1_IP="${CLIENT1_IP:-10.20.0.10}"
FRR_CORE_IP="${FRR_CORE_IP:-10.12.0.2}"
VICTIM_IP="${VICTIM_IP:-198.51.100.100}"
CANARY_IP="${CANARY_IP:-198.51.100.1}"

ATTACK_PORT="${ATTACK_PORT:-9999}"
ATTACK_DURATION="${ATTACK_DURATION:-15}"
ATTACK_PAYLOAD_BYTES="${ATTACK_PAYLOAD_BYTES:-1200}"
ATTACK_RATE_PPS="${ATTACK_RATE_PPS:-2000}"

DETECT_TIMEOUT="${DETECT_TIMEOUT:-45}"
DETAILS_TIMEOUT="${DETAILS_TIMEOUT:-15}"
UNBAN_TIMEOUT="${UNBAN_TIMEOUT:-180}"

FNM_LOG_DIR="${FNM_LOG_DIR:-/var/log/fastnetmon_rtbh}"
FNM_ATTACK_FILE="${FNM_ATTACK_FILE:-${FNM_LOG_DIR}/latest_attack.txt}"
FNM_EVENTS_FILE="${FNM_EVENTS_FILE:-${FNM_LOG_DIR}/events.jsonl}"

EVIDENCE_DIR="${EVIDENCE_DIR:-$HOME/fn-lab/tests/e2e_evidence}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
SSH_OPTS="-n -i ${SSH_KEY} -o StrictHostKeyChecking=no -o BatchMode=yes"

mkdir -p "${EVIDENCE_DIR}"

utc_now() { date -u +"%Y-%m-%dT%H:%M:%SZ"; }
epoch_now() { date -u +%s; }

ssh_ci() {
  ssh ${SSH_OPTS} "netops@${CI_IP}" "$@"
}

ssh_client1() {
  local cmd="$1"
  ssh ${SSH_OPTS} "netops@${CI_IP}" "ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes netops@${CLIENT1_IP} $(printf '%q' "${cmd}")"
}

ssh_frr() {
  local cmd="$1"
  ssh ${SSH_OPTS} "netops@${CI_IP}" "ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes netops@${FRR_CORE_IP} $(printf '%q' "${cmd}")"
}

echo "============================================================"
echo " FastNetMon + GoBGP RTBH Live End-to-End Test"
echo " Started (UTC): $(utc_now)"
echo " Victim: ${VICTIM_IP} | Canary: ${CANARY_IP}"
echo " Evidence Dir: ${EVIDENCE_DIR}"
echo "============================================================"

# ------------------------------------------------------------
# STAGE A: BASELINE
# ------------------------------------------------------------
STAGE_A_UTC="$(utc_now)"
echo ""
echo "[Stage A] Baseline verification (${STAGE_A_UTC})"

{
  echo "=== Timestamp (UTC): ${STAGE_A_UTC} ==="
  echo "--- ci: gobgp neighbor ---"
  ssh_ci "gobgp neighbor"
  echo ""
  echo "--- ci: gobgp global rib -a ipv4 ---"
  ssh_ci "gobgp global rib -a ipv4"
  echo ""
  echo "--- frr-core: show bgp ipv4 unicast summary ---"
  ssh_frr "sudo vtysh -c 'show bgp ipv4 unicast summary'"
  echo ""
  echo "--- frr-core: show ip route ${VICTIM_IP} ---"
  ssh_frr "sudo vtysh -c 'show ip route ${VICTIM_IP}'"
  echo ""
  echo "--- frr-core: ip route show ${VICTIM_IP} ---"
  ssh_frr "ip route show ${VICTIM_IP} || true"
  echo ""
  echo "--- frr-core: ip route get ${VICTIM_IP} ---"
  ssh_frr "ip route get ${VICTIM_IP}"
} | tee "${EVIDENCE_DIR}/baseline_evidence.txt"

if ! grep -Eq "10\.12\.0\.2.*Establ" "${EVIDENCE_DIR}/baseline_evidence.txt"; then
  echo "ERROR: GoBGP neighbor 10.12.0.2 is NOT Established in Stage A!" >&2
  exit 1
fi

if ssh_ci "gobgp global rib -a ipv4" | grep -q "${VICTIM_IP}/32"; then
  echo "ERROR: ${VICTIM_IP}/32 is already in GoBGP RIB before test started!" >&2
  exit 1
fi

{
  echo "=== Stage A Baseline Ping (UTC: $(utc_now)) ==="
  echo "--- client1 -> victim (${VICTIM_IP}) ---"
  ssh_client1 "ping -c 3 -W 1 ${VICTIM_IP}"
  echo ""
  echo "--- client1 -> canary (${CANARY_IP}) ---"
  ssh_client1 "ping -c 2 -W 1 ${CANARY_IP}"
} | tee "${EVIDENCE_DIR}/ping_baseline.txt"

echo "[Stage A] PASS: BGP Established, no blackhole route, victim & canary reachable."

# ------------------------------------------------------------
# STAGE B: BOUNDED ATTACK + DETECTION + RTBH MITIGATION
# ------------------------------------------------------------
PREV_EVENTS_LINES="$(ssh_ci "if [ -f '${FNM_EVENTS_FILE}' ]; then wc -l < '${FNM_EVENTS_FILE}'; else echo 0; fi")"
ATTACK_START_UTC="$(utc_now)"
ATTACK_START_EPOCH="$(epoch_now)"
echo ""
echo "[Stage B] Launching bounded UDP flood from client1 -> ${VICTIM_IP}:${ATTACK_PORT} (${ATTACK_START_UTC})"

# Run bounded flood on client1 in background so we can measure exact time-to-detect
ssh_client1 "python3 /home/netops/udp_flood.py --target ${VICTIM_IP} --port ${ATTACK_PORT} --duration ${ATTACK_DURATION} --payload-bytes ${ATTACK_PAYLOAD_BYTES} --rate-pps ${ATTACK_RATE_PPS}" \
  > "${EVIDENCE_DIR}/attack_generator_output.txt" 2>&1 &
ATTACK_PID=$!

DETECTED=0
BAN_DETECT_UTC=""
BAN_DETECT_EPOCH=0
DEADLINE=$(( $(epoch_now) + DETECT_TIMEOUT ))

while [ "$(epoch_now)" -le "${DEADLINE}" ]; do
  RIB_OUT="$(ssh_ci "gobgp global rib -a ipv4" 2>/dev/null || true)"
  if echo "${RIB_OUT}" | grep -q "${VICTIM_IP}/32"; then
    BAN_DETECT_UTC="$(utc_now)"
    BAN_DETECT_EPOCH="$(epoch_now)"
    DETECTED=1
    break
  fi
  sleep 1
done

if [ "${DETECTED}" -ne 1 ]; then
  wait "${ATTACK_PID}" || true
  cat "${EVIDENCE_DIR}/attack_generator_output.txt"
  echo "ERROR: Timed out after ${DETECT_TIMEOUT}s waiting for ${VICTIM_IP}/32 in GoBGP RIB!" >&2
  exit 1
fi

DETECT_LATENCY=$(( BAN_DETECT_EPOCH - ATTACK_START_EPOCH ))
echo "[Stage B] RTBH route ${VICTIM_IP}/32 detected in GoBGP RIB at ${BAN_DETECT_UTC} (${DETECT_LATENCY}s after attack start)!"

# Wait briefly for FastNetMon notify script to flush ban + Attack traffic dump to latest_attack.txt
DETAILS_DEADLINE=$(( $(epoch_now) + DETAILS_TIMEOUT ))
DETAILS_READY=0
while [ "$(epoch_now)" -le "${DETAILS_DEADLINE}" ]; do
  NEW_EVENTS="$(ssh_ci "if [ -f '${FNM_EVENTS_FILE}' ]; then tail -n +$((PREV_EVENTS_LINES + 1)) '${FNM_EVENTS_FILE}'; fi" 2>/dev/null || true)"
  if echo "${NEW_EVENTS}" | grep -Eq '"action": *"(ban|attack_details)"' && ssh_ci "test -s '${FNM_ATTACK_FILE}'" 2>/dev/null; then
    DETAILS_READY=1
    break
  fi
  sleep 1
done
# Give FRR 1s to install the recursive kernel blackhole route
sleep 1
echo "[Stage B] FastNetMon ban details ready=${DETAILS_READY} (UTC: $(utc_now))"

echo "[Stage B] Capturing mitigation control-plane & data-plane evidence..."
{
  echo "=== ci: gobgp global rib -a ipv4 (UTC: $(utc_now)) ==="
  ssh_ci "gobgp global rib -a ipv4"
  echo ""
  echo "=== ci: gobgp global rib -a ipv4 ${VICTIM_IP}/32 ==="
  ssh_ci "gobgp global rib -a ipv4 ${VICTIM_IP}/32"
} | tee "${EVIDENCE_DIR}/gobgp_rib.txt"

ssh_frr "sudo vtysh -c 'show bgp ipv4 unicast ${VICTIM_IP}/32'" | tee "${EVIDENCE_DIR}/frr_bgp_route.txt"
ssh_frr "sudo vtysh -c 'show ip route ${VICTIM_IP}'" | tee "${EVIDENCE_DIR}/frr_ip_route.txt"

{
  echo "=== frr-core: ip route show ${VICTIM_IP} (UTC: $(utc_now)) ==="
  ssh_frr "ip route show ${VICTIM_IP}"
  echo ""
  echo "=== frr-core: ip route get ${VICTIM_IP} ==="
  ssh_frr "ip route get ${VICTIM_IP} 2>&1 || true"
} | tee "${EVIDENCE_DIR}/kernel_route.txt"

# Capture FastNetMon attack details and event log
ssh_ci "cat '${FNM_ATTACK_FILE}'" > "${EVIDENCE_DIR}/attack_details.txt"
ssh_ci "cat '${FNM_EVENTS_FILE}'" > "${EVIDENCE_DIR}/fastnetmon_events.jsonl"

# Verify data-plane mitigation: victim MUST fail (100% loss), canary MUST succeed (0% loss)
set +e
VICTIM_MIT_OUT="$(ssh_client1 "ping -c 3 -W 1 ${VICTIM_IP}" 2>&1)"
VICTIM_MIT_RC=$?
CANARY_MIT_OUT="$(ssh_client1 "ping -c 2 -W 1 ${CANARY_IP}" 2>&1)"
CANARY_MIT_RC=$?
set -e

{
  echo "=== Stage B Mitigated Ping (UTC: $(utc_now)) ==="
  echo "--- client1 -> victim (${VICTIM_IP}) [rc=${VICTIM_MIT_RC}] ---"
  echo "${VICTIM_MIT_OUT}"
  echo ""
  echo "--- client1 -> canary (${CANARY_IP}) [rc=${CANARY_MIT_RC}] ---"
  echo "${CANARY_MIT_OUT}"
} | tee "${EVIDENCE_DIR}/ping_mitigated.txt"

# Wait for bounded attack generator to exit cleanly
wait "${ATTACK_PID}"
ATTACK_END_UTC="$(utc_now)"
echo ""
echo "--- Attack Generator Output ---"
cat "${EVIDENCE_DIR}/attack_generator_output.txt"

if [ "${VICTIM_MIT_RC}" -eq 0 ]; then
  echo "ERROR: Victim ${VICTIM_IP} STILL responded to ping during RTBH mitigation!" >&2
  exit 1
fi
if [ "${CANARY_MIT_RC}" -ne 0 ]; then
  echo "ERROR: Canary ${CANARY_IP} failed ping during RTBH mitigation (collateral damage)!" >&2
  exit 1
fi

echo "[Stage B] PASS: ${VICTIM_IP}/32 blackholed (100% loss); canary ${CANARY_IP} unaffected (0% loss)."

# ------------------------------------------------------------
# STAGE C: RECOVERY (AUTO-UNBAN + BGP WITHDRAW)
# ------------------------------------------------------------
echo ""
echo "[Stage C] Waiting for FastNetMon auto-unban & GoBGP withdrawal (timeout=${UNBAN_TIMEOUT}s)..."

UNBANNED=0
UNBAN_UTC=""
UNBAN_EPOCH=0
UNBAN_DEADLINE=$(( $(epoch_now) + UNBAN_TIMEOUT ))

while [ "$(epoch_now)" -le "${UNBAN_DEADLINE}" ]; do
  RIB_OUT="$(ssh_ci "gobgp global rib -a ipv4" 2>/dev/null || true)"
  if ! echo "${RIB_OUT}" | grep -q "${VICTIM_IP}/32"; then
    UNBAN_UTC="$(utc_now)"
    UNBAN_EPOCH="$(epoch_now)"
    UNBANNED=1
    break
  fi
  sleep 2
done

if [ "${UNBANNED}" -ne 1 ]; then
  echo "ERROR: Timed out after ${UNBAN_TIMEOUT}s waiting for ${VICTIM_IP}/32 withdrawal!" >&2
  exit 1
fi

BAN_DURATION=$(( UNBAN_EPOCH - BAN_DETECT_EPOCH ))
echo "[Stage C] Route ${VICTIM_IP}/32 withdrawn at ${UNBAN_UTC} (total active blackhole duration ~${BAN_DURATION}s)."

# Allow brief propagation to frr-core & unban log flush
sleep 2

# Refresh events.jsonl so unban event is also captured alongside ban + attack_details
ssh_ci "cat '${FNM_EVENTS_FILE}'" > "${EVIDENCE_DIR}/fastnetmon_events.jsonl"

{
  echo "=== Stage C Recovery Evidence (UTC: $(utc_now)) ==="
  echo "--- ci: gobgp global rib -a ipv4 ---"
  ssh_ci "gobgp global rib -a ipv4"
  echo ""
  echo "--- frr-core: show bgp ipv4 unicast ${VICTIM_IP}/32 ---"
  ssh_frr "sudo vtysh -c 'show bgp ipv4 unicast ${VICTIM_IP}/32'"
  echo ""
  echo "--- frr-core: show ip route ${VICTIM_IP} ---"
  ssh_frr "sudo vtysh -c 'show ip route ${VICTIM_IP}'"
  echo ""
  echo "--- frr-core: ip route show ${VICTIM_IP} ---"
  ssh_frr "ip route show ${VICTIM_IP} || true"
  echo ""
  echo "--- frr-core: ip route get ${VICTIM_IP} ---"
  ssh_frr "ip route get ${VICTIM_IP}"
} | tee "${EVIDENCE_DIR}/recovery_evidence.txt"

{
  echo "=== Stage C Recovered Ping (UTC: $(utc_now)) ==="
  echo "--- client1 -> victim (${VICTIM_IP}) ---"
  ssh_client1 "ping -c 3 -W 1 ${VICTIM_IP}"
  echo ""
  echo "--- client1 -> canary (${CANARY_IP}) ---"
  ssh_client1 "ping -c 2 -W 1 ${CANARY_IP}"
} | tee "${EVIDENCE_DIR}/ping_recovered.txt"

cat <<JSON > "${EVIDENCE_DIR}/run_timing.json"
{
  "victim_ip": "${VICTIM_IP}",
  "canary_ip": "${CANARY_IP}",
  "stage_a_utc": "${STAGE_A_UTC}",
  "attack_start_utc": "${ATTACK_START_UTC}",
  "attack_end_utc": "${ATTACK_END_UTC}",
  "ban_detected_utc": "${BAN_DETECT_UTC}",
  "detect_latency_sec": ${DETECT_LATENCY},
  "details_callback_ready": ${DETAILS_READY},
  "unban_detected_utc": "${UNBAN_UTC}",
  "active_ban_duration_sec": ${BAN_DURATION}
}
JSON

echo ""
echo "============================================================"
echo " ALL STAGES (A, B, C) PASSED!"
echo " Detection latency : ${DETECT_LATENCY}s"
echo " Blackhole duration: ${BAN_DURATION}s"
echo " Evidence bundle   : ${EVIDENCE_DIR}"
echo "============================================================"
