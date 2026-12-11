#!/usr/bin/env bash
# Clean up OpenNMS Horizon lab services, lab namespaces, and br-lab inside the VM.
# Does NOT delete the VM or uninstall packages.
set -euo pipefail

echo "[1/3] Stopping OpenNMS Horizon service..."
sudo systemctl stop opennms || true
systemctl is-active opennms || true

echo "[2/3] Stopping lab device processes and removing isolated namespaces..."
for dev in lab-core-01 lab-dist-01 lab-edge-01 lab-app-01; do
  short="${dev#lab-}"
  sudo systemctl stop "lab-http-${dev}.service" 2>/dev/null || true
  sudo systemctl reset-failed "lab-http-${dev}.service" 2>/dev/null || true
  if [ -f "/run/lab-devices/${dev}.snmpd.pid" ]; then
    sudo kill "$(cat /run/lab-devices/${dev}.snmpd.pid)" 2>/dev/null || true
    sudo rm -f "/run/lab-devices/${dev}.snmpd.pid"
  fi
  sudo ip netns del "$dev" 2>/dev/null || true
  sudo ip link del "vh-${short}" 2>/dev/null || true
done

echo "[3/3] Removing lab-only bridge br-lab..."
sudo ip link del br-lab 2>/dev/null || true

echo "Remaining namespaces: $(ip netns list | wc -l)"
echo "Port 8980 listeners: $(sudo ss -tlnp | grep ':8980 ' | wc -l)"
echo "Cleanup inside the VM is complete. Stop the VM on Hyper-V without deleting it."
