#!/usr/bin/env bash
# Non-destructive cleanup: stop Vault service cleanly without deleting data, VM, or disks.
set -euo pipefail

echo "=== Non-Destructive Vault Lab Cleanup ==="
echo "Stopping vault.service (preserving /opt/vault/data and VM state)..."
sudo systemctl stop vault.service

echo "Checking service state:"
systemctl is-active vault.service || true

echo "Checking port 8200 listener (should be empty):"
ss -tlnp | grep ':8200' || echo "No listener on port 8200."

echo "Cleanup complete. Vault is stopped; VM and disks remain intact."
echo "From the Windows host, stop the VM cleanly with:"
echo "  Stop-VM -Name vault-web-gui-demo-vm"
