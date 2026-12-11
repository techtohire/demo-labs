#!/usr/bin/env bash
# Stop ISC Stork and ISC Kea services cleanly inside the isolated VM without deleting config or DB state.
set -euo pipefail

echo "=== Stopping Stork and Kea services ==="
sudo systemctl stop isc-stork-agent isc-stork-server isc-kea-ctrl-agent isc-kea-dhcp4-server
sleep 1

for svc in isc-stork-agent isc-stork-server isc-kea-ctrl-agent isc-kea-dhcp4-server; do
  printf "%-24s %s\n" "$svc" "$(systemctl is-active "$svc" || true)"
done

echo "=== Checking remaining listeners ==="
sudo ss -tlnp | grep -E "8080|8081|8000" || echo "No Stork/Kea TCP listeners active"
sudo ss -ulnp | grep -E ":67 " || echo "No Kea UDP/67 listeners active"

echo "Next on Hyper-V host (PowerShell): Stop-VM -Name 'kea-stork-gui-demo-vm'"
