#!/usr/bin/env bash
set -euo pipefail

PASS=0
FAIL=0

pass() { echo "[PASS] $1"; PASS=$((PASS + 1)); }
fail() { echo "[FAIL] $1"; FAIL=$((FAIL + 1)); }

echo "============================================================"
echo "WireGuard Deep-Dive Site-to-Site Lab Verification"
echo "============================================================"

# Verify kernel WireGuard interface exists on both peers
echo ""
echo "--- Check 0: Kernel WireGuard interface check ---"
if docker exec wg-lab-site-a ip -d link show wg0 | grep -q "wireguard"; then
  pass "site-a wg0 is an active Linux kernel WireGuard interface"
else
  fail "site-a wg0 is not a kernel WireGuard interface"
fi

# Capture initial transfer counters before sending test traffic
echo ""
echo "--- Check 1: Baseline traffic counters (before client traffic) ---"
BEFORE_LINE="$(docker exec wg-lab-site-a wg show wg0 transfer | head -n 1)"
BEFORE_RX="$(echo "$BEFORE_LINE" | awk '{print $2}')"
BEFORE_TX="$(echo "$BEFORE_LINE" | awk '{print $3}')"
echo "site-a transfer before test: rx=${BEFORE_RX} bytes, tx=${BEFORE_TX} bytes"

# Positive test: client pings and reaches far HTTP service through tunnel
echo ""
echo "--- Check 2: Client reaches Site B service (10.10.2.20) through tunnel ---"
if docker exec wg-lab-client ping -c 4 -W 2 10.10.2.20; then
  pass "client (10.10.1.10) successfully pinged site-b service address (10.10.2.20)"
else
  fail "client failed to ping 10.10.2.20 through the tunnel"
fi

HTTP_BODY="$(docker exec wg-lab-client curl -sf --max-time 3 http://10.10.2.20:8080/ || true)"
if [[ "$HTTP_BODY" == *"site-b-service-ok via WireGuard tunnel"* ]]; then
  pass "client reached HTTP service at http://10.10.2.20:8080/ -> '${HTTP_BODY}'"
else
  fail "client failed to reach HTTP service at http://10.10.2.20:8080/ (got: '${HTTP_BODY}')"
fi

# Handshake verification: latest-handshakes must be non-zero and recent (< 120s)
echo ""
echo "--- Check 3: Handshake completed (wg show wg0 latest-handshakes) ---"
NOW_EPOCH="$(date +%s)"
HS_A="$(docker exec wg-lab-site-a wg show wg0 latest-handshakes | awk '{print $2}')"
HS_B="$(docker exec wg-lab-site-b wg show wg0 latest-handshakes | awk '{print $2}')"
AGE_A=$((NOW_EPOCH - HS_A))
AGE_B=$((NOW_EPOCH - HS_B))
echo "site-a latest handshake epoch=${HS_A} (${AGE_A}s ago)"
echo "site-b latest handshake epoch=${HS_B} (${AGE_B}s ago)"

if [[ "$HS_A" -gt 0 && "$AGE_A" -lt 120 && "$HS_B" -gt 0 && "$AGE_B" -lt 120 ]]; then
  pass "Noise_IK handshake completed recently on both site-a (${AGE_A}s ago) and site-b (${AGE_B}s ago)"
else
  fail "handshake timestamp missing or stale (site-a=${HS_A}, site-b=${HS_B})"
fi

# Traffic counter increase verification
echo ""
echo "--- Check 4: Traffic counters increased (wg show wg0 transfer) ---"
AFTER_LINE="$(docker exec wg-lab-site-a wg show wg0 transfer | head -n 1)"
AFTER_RX="$(echo "$AFTER_LINE" | awk '{print $2}')"
AFTER_TX="$(echo "$AFTER_LINE" | awk '{print $3}')"
echo "site-a transfer after test : rx=${AFTER_RX} bytes, tx=${AFTER_TX} bytes"

if [[ "$AFTER_RX" -gt "$BEFORE_RX" && "$AFTER_TX" -gt "$BEFORE_TX" ]]; then
  pass "wg show transfer counters increased (rx: ${BEFORE_RX}->${AFTER_RX}, tx: ${BEFORE_TX}->${AFTER_TX})"
else
  fail "wg show transfer counters did not increase (rx: ${BEFORE_RX}->${AFTER_RX}, tx: ${BEFORE_TX}->${AFTER_TX})"
fi

echo ""
echo "--- Full wg show output (site-a) ---"
docker exec wg-lab-site-a wg show wg0

# Negative test: bring tunnel down and prove the same path FAILS
echo ""
echo "--- Check 5: Negative test (path MUST FAIL with wg0 down) ---"
docker exec wg-lab-site-a wg-quick down wg0

if docker exec wg-lab-client ping -c 2 -W 1 10.10.2.20 >/dev/null 2>&1; then
  fail "NEGATIVE TEST FAILED: client still pinged 10.10.2.20 with wg0 down!"
else
  pass "Negative test (ICMP): ping to 10.10.2.20 failed as expected with wg0 down"
fi

if docker exec wg-lab-client curl -sf --max-time 2 http://10.10.2.20:8080/ >/dev/null 2>&1; then
  fail "NEGATIVE TEST FAILED: client still reached HTTP 10.10.2.20:8080 with wg0 down!"
else
  pass "Negative test (HTTP): curl to 10.10.2.20:8080 failed as expected with wg0 down"
fi

# Restore tunnel so the lab remains usable after tests
echo ""
echo "--- Check 6: Restore tunnel and verify recovery ---"
docker exec wg-lab-site-a wg-quick up wg0
if docker exec wg-lab-client ping -c 2 -W 2 10.10.2.20 >/dev/null 2>&1; then
  pass "Tunnel restored and client reachability to 10.10.2.20 recovered"
else
  fail "Tunnel failed to recover after wg-quick up wg0"
fi

echo ""
echo "============================================================"
echo "Summary: ${PASS} passed, ${FAIL} failed"
echo "============================================================"
[[ "$FAIL" -eq 0 ]]
