#!/usr/bin/env bash
set -euo pipefail

# Official Ubuntu 24.04 LTS Cockpit installation with loopback-only systemd drop-in.
# Run inside an isolated Ubuntu 24.04 LTS VM.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[1/5] Updating apt package index..."
sudo apt-get update -y

echo "[2/5] Installing official Ubuntu Cockpit packages..."
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
  cockpit \
  cockpit-networkmanager \
  cockpit-storaged \
  cockpit-packagekit \
  network-manager

echo "[3/5] Installing official systemd drop-in at /etc/systemd/system/cockpit.socket.d/listen.conf..."
sudo mkdir -p /etc/systemd/system/cockpit.socket.d
sudo cp "${SCRIPT_DIR}/listen.conf" /etc/systemd/system/cockpit.socket.d/listen.conf
sudo chmod 0644 /etc/systemd/system/cockpit.socket.d/listen.conf

echo "[4/5] Reloading systemd and restarting cockpit.socket..."
sudo systemctl daemon-reload
sudo systemctl enable --now cockpit.socket
sudo systemctl restart cockpit.socket

echo "[5/5] Active listener check:"
sudo ss -tlnp | grep 9090 || true
echo "Done. Access Cockpit locally at https://127.0.0.1:9090"
