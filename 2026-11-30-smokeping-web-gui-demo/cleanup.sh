#!/usr/bin/env bash
# cleanup.sh — Stop Apache and SmokePing cleanly inside the VM and remove the
# temporary isolated veth namespaces without deleting the VM or its VHDX.
set -euo pipefail

echo "Stopping smokeping and apache2 services..."
sudo systemctl stop smokeping || true
sudo systemctl stop apache2 || true

echo "Removing temporary isolated RFC 5737 network namespaces..."
for ns in ns_clean ns_jitter ns_loss; do
  sudo ip netns del "$ns" 2>/dev/null || true
done

echo "Confirming services are stopped and port 80 is closed..."
systemctl is-active smokeping || true
systemctl is-active apache2 || true
if sudo ss -tlnp | grep -qE 'apache2|:80\b'; then
  echo "  [WARN] Something is still listening on port 80"
else
  echo "  [OK] No web listener on port 80"
fi

echo "Cleanup inside VM complete. On the Hyper-V host, stop (do not delete) the VM:"
echo "  Stop-VM -Name smokeping-gui-demo-vm"
