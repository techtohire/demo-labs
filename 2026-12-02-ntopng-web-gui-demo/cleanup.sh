#!/usr/bin/env bash
set -euo pipefail

# Cleanly stops ntopng and lab traffic services while leaving the VM and files intact.
NTOPNG_INTERFACE="${NTOPNG_INTERFACE:-veth-lab0}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run as root (for example: sudo bash cleanup.sh)"
  exit 1
fi

echo "[1/4] Stopping lab traffic generator (if running)..."
pkill -f "lab_traffic_gen.py" 2>/dev/null || true

echo "[2/4] Stopping ntopng and redis-server services..."
systemctl stop ntopng 2>/dev/null || true
systemctl stop redis-server 2>/dev/null || true

echo "[3/4] Removing isolated lab veth interface and namespace..."
ip route del 203.0.113.0/24 2>/dev/null || true
ip route del 192.0.2.0/24 2>/dev/null || true
ip link del "${NTOPNG_INTERFACE}" 2>/dev/null || true
ip netns del labns 2>/dev/null || true

echo "[4/4] Verifying services are stopped..."
echo "  ntopng: $(systemctl is-active ntopng 2>/dev/null || true)"
echo "  redis-server: $(systemctl is-active redis-server 2>/dev/null || true)"
echo "Cleanup complete. Installed packages and VM files remain intact."
