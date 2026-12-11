#!/usr/bin/env bash
# Non-destructive cleanup: stops the demo job and Nomad service without deleting the VM or disks.
set -euo pipefail

echo "==> Stopping demo job 'web-service' (if running)..."
if systemctl is-active --quiet nomad; then
  nomad job stop web-service 2>/dev/null || true
  sleep 2
  nomad job status || true
fi

echo "==> Stopping Nomad systemd service (non-destructive)..."
sudo systemctl stop nomad || true
sudo systemctl is-active nomad || echo "nomad.service is now inactive (stopped)."

echo "==> Verifying port 4646 is closed..."
if sudo ss -tlnp | grep -q ":4646\b"; then
  echo "WARNING: Port 4646 is still listening."
  exit 1
else
  echo "OK: Port 4646 is no longer listening."
fi

echo "NON-DESTRUCTIVE CLEANUP COMPLETE. VM and disk files remain intact."
