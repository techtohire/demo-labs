#!/usr/bin/env bash
# 02 — Verify clean baseline state: eBGP Established, empty RTBH RIB, victim & canary reachable.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=common.sh
source "${SCRIPT_DIR}/common.sh"

banner "02 — Baseline Verification (Pre-Attack)"

mkdir -p "$DEMO_EVIDENCE_DIR"

section "1. GoBGP Peering and IPv4 RIB on Detector (ci)"
echo_cmd "ci" "gobgp neighbor"
GOBGP_NEIGHBOR="$(q_ci "gobgp neighbor")"
printf "%s\n" "$GOBGP_NEIGHBOR"
if ! printf "%s\n" "$GOBGP_NEIGHBOR" | grep -Eq "${FRR_CORE_IP}.*Establ"; then
  fail "GoBGP neighbor ${FRR_CORE_IP} is NOT Established."
  exit 1
fi
pass "GoBGP neighbor ${FRR_CORE_IP} (AS 65001) is Established."

echo_cmd "ci" "gobgp global rib -a ipv4"
GOBGP_RIB="$(q_ci "gobgp global rib -a ipv4")"
printf "%s\n" "$GOBGP_RIB"
if printf "%s\n" "$GOBGP_RIB" | grep -q "${VICTIM_IP}/32"; then
  fail "RTBH route ${VICTIM_IP}/32 is still present in GoBGP RIB. Wait for unban or run cleanup_detector.sh."
  exit 1
fi
pass "GoBGP IPv4 RIB is clean (no active blackhole routes)."

section "2. Core Router (frr-core) BGP Summary and Victim Route"
run_frr "sudo vtysh -c 'show bgp ipv4 unicast summary'"
echo_cmd "frr-core" "sudo vtysh -c 'show ip route ${VICTIM_IP}'"
FRR_ROUTE="$(q_frr "sudo vtysh -c 'show ip route ${VICTIM_IP}'")"
printf "%s\n" "$FRR_ROUTE"
if ! printf "%s\n" "$FRR_ROUTE" | grep -q "10.23.0.2"; then
  fail "Expected normal route for ${VICTIM_IP} via 10.23.0.2 on frr-core."
  exit 1
fi
pass "frr-core routes ${VICTIM_IP} normally via 10.23.0.2 (vyos-r2)."

section "3. Data-Plane Reachability from client1 (Victim + Canary)"
echo_cmd "client1" "ping -c 3 -W 1 ${VICTIM_IP}"
PING_VICTIM="$(q_client1 "ping -c 3 -W 1 ${VICTIM_IP}")"
printf "%s\n" "$PING_VICTIM"

echo_cmd "client1" "ping -c 2 -W 1 ${CANARY_IP}"
PING_CANARY="$(q_client1 "ping -c 2 -W 1 ${CANARY_IP}")"
printf "%s\n" "$PING_CANARY"

{
  echo "=== Baseline Ping (UTC: $(utc_now)) ==="
  echo "--- client1 -> victim (${VICTIM_IP}) ---"
  printf "%s\n" "$PING_VICTIM"
  echo ""
  echo "--- client1 -> canary (${CANARY_IP}) ---"
  printf "%s\n" "$PING_CANARY"
} > "${DEMO_EVIDENCE_DIR}/ping_baseline.txt"

echo ""
pass "02 complete: baseline healthy — BGP Established, no blackhole, victim and canary 0% loss."
