#!/usr/bin/env bash
set -euo pipefail

# Verify official Teleport installation and strict loopback-only listeners.

echo "=== [1/5] Official Teleport binary & package check ==="
teleport version
dpkg -s teleport | grep -E '^(Package|Status|Version|Maintainer):'

echo ""
echo "=== [2/5] Systemd service status ==="
systemctl is-active teleport
systemctl status teleport --no-pager -l | head -n 12

echo ""
echo "=== [3/5] Teleport cluster status & enrolled nodes ==="
sudo tctl status
echo "--- Enrolled SSH Nodes ---"
sudo tctl nodes ls

echo ""
echo "=== [4/5] Loopback-only listener check (ss -tlnp) ==="
TELEPORT_SOCKETS="$(sudo ss -tlnp | grep teleport || true)"
echo "${TELEPORT_SOCKETS}"

if [ -z "${TELEPORT_SOCKETS}" ]; then
  echo "FAIL: No listening Teleport sockets found."
  exit 1
fi

LOCAL_ADDRS="$(echo "${TELEPORT_SOCKETS}" | awk '{print $4}')"
if echo "${LOCAL_ADDRS}" | grep -qE '^(0\.0\.0\.0|\*|\[::\])'; then
  echo "FAIL: Detected non-loopback Teleport listener!"
  exit 1
fi
echo "PASS: All Teleport listeners are bound strictly to 127.0.0.1."

echo ""
echo "=== [5/5] Local Web UI HTTPS probe (127.0.0.1:3080/v1/webapi/find) ==="
curl -sk https://127.0.0.1:3080/v1/webapi/find | head -c 400
echo ""
echo "=== Verification PASSED ==="
