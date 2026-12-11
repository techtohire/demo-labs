#!/usr/bin/env bash
set -euo pipefail

# Safely stop Cockpit socket and service inside the VM without deleting the VM.
echo "[1/3] Stopping cockpit.socket and cockpit.service..."
sudo systemctl stop cockpit.socket cockpit.service 2>/dev/null || true

echo "[2/3] Checking systemd unit states..."
systemctl is-active cockpit.socket 2>/dev/null || echo "cockpit.socket: inactive"
systemctl is-active cockpit.service 2>/dev/null || echo "cockpit.service: inactive"

echo "[3/3] Confirming TCP port 9090 is no longer listening..."
if sudo ss -tlnp | grep -q ':9090'; then
  echo "  [WARN] Port 9090 still appears in ss output:"
  sudo ss -tlnp | grep ':9090'
else
  echo "  [OK] No listener on TCP port 9090."
fi

echo "Cleanup complete. Remember to stop the Hyper-V VM from the host (do not delete the VM)."
