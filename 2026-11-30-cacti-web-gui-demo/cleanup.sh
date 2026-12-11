#!/usr/bin/env bash
# Stop Cacti lab services cleanly inside the VM without deleting data or the VM.
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root (sudo bash cleanup.sh)." >&2
  exit 1
fi

echo "=== Stopping Cacti lab services (data and VM remain intact) ==="
systemctl stop apache2 snmpd mariadb || true
systemctl is-active apache2 snmpd mariadb || true
echo "Services stopped cleanly. On the Windows host, stop the VM with: Stop-VM -Name cacti-gui-demo-vm"
