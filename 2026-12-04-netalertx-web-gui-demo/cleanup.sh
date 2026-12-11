#!/usr/bin/env bash
# Cleanup script: stops NetAlertX container, removes lab namespaces, bridge, and nftables table.
# Does NOT delete the VM or its virtual disk.
set -euo pipefail

LAB_DIR="${HOME}/netalertx-lab"

echo "[1/4] Stopping NetAlertX container..."
if [ -f "${LAB_DIR}/docker-compose.yml" ]; then
  cd "${LAB_DIR}"
  sudo docker compose stop
fi

echo "[2/4] Removing lab device namespaces..."
for ns in ns-printer ns-camera ns-laptop ns-rogue; do
  sudo ip netns del "$ns" 2>/dev/null || true
done

echo "[3/4] Removing lab bridge br-lab..."
sudo ip link set br-lab down 2>/dev/null || true
sudo ip link del br-lab 2>/dev/null || true

echo "[4/4] Removing nftables netalertx_guard table..."
sudo nft delete table inet netalertx_guard 2>/dev/null || true

echo "Cleanup inside VM complete. Stop the Hyper-V VM from the host (do not delete it)."
