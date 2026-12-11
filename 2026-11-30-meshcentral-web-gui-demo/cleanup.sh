#!/usr/bin/env bash
set -euo pipefail

echo "=== Stopping MeshCentral service cleanly (VM and VHDX are preserved) ==="
if systemctl is-active --quiet meshcentral.service; then
  sudo systemctl stop meshcentral.service
  echo "Stopped meshcentral.service."
else
  echo "meshcentral.service is already stopped."
fi

if systemctl is-enabled --quiet meshcentral.service 2>/dev/null; then
  sudo systemctl disable meshcentral.service
  echo "Disabled meshcentral.service."
fi

echo "=== Verifying no MeshCentral listeners remain ==="
if sudo ss -tulpn | grep -E '127\.0\.0\.1:(80|443)\b'; then
  echo "WARN: port 80 or 443 still bound" >&2
  exit 1
else
  echo "PASS: 127.0.0.1:80 and 127.0.0.1:443 are closed."
fi
echo "Cleanup inside VM complete. Next, stop the Hyper-V VM from the host without deleting it:"
echo "  Stop-VM -Name meshcentral-gui-demo-vm"
