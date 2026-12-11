#!/usr/bin/env bash
set -euo pipefail

# Non-destructive cleanup: stops Consul and demo HTTP services while leaving
# the Ubuntu VM, its disks, and configuration intact.

echo "[1/3] Stopping any local demo mock HTTP service..."
if systemctl list-unit-files | grep -q '^lab-web-demo.service'; then
  sudo systemctl stop lab-web-demo.service || true
  sudo systemctl disable lab-web-demo.service || true
fi

echo "[2/3] Stopping consul.service cleanly (non-destructive)..."
sudo systemctl stop consul.service

echo "[3/3] Verifying Consul is stopped and no port 8500/8600 listeners remain..."
systemctl is-active consul.service || echo "consul.service is stopped (expected)."
sudo ss -tulpn | grep -E ':8500|:8600' || echo "No listeners on 8500 or 8600."

echo "Non-destructive cleanup complete. VM and disks remain intact."
