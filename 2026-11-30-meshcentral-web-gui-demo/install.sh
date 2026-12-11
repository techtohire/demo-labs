#!/usr/bin/env bash
set -euo pipefail

# Official MeshCentral npm install on Ubuntu 24.04 LTS (isolated VM, loopback-only)
# Follows https://docs.meshcentral.com/install/quickstart/ and Ubuntu security guidance:
# - Installs official Node.js LTS and npm
# - Creates dedicated non-root 'meshcentral' system user
# - Runs 'npm install meshcentral' WITHOUT sudo (as non-root meshcentral user)
# - Binds HTTP (80) and HTTPS (443) strictly to 127.0.0.1 and disables LAN multicast discovery

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[1/5] Installing official Node.js 22 LTS, npm, jq, and libcap2-bin..."
export DEBIAN_FRONTEND=noninteractive
sudo apt-get update -qq
sudo apt-get install -y -qq ca-certificates curl gnupg jq libcap2-bin
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - >/dev/null
sudo apt-get install -y -qq nodejs
echo "Node: $(node -v) | npm: $(npm -v)"

echo "[2/5] Allowing non-root node binary to bind 127.0.0.1:80 and 127.0.0.1:443..."
sudo setcap cap_net_bind_service=+ep "$(readlink -f "$(which node)")"

echo "[3/5] Creating dedicated non-root meshcentral user and /opt/meshcentral..."
if ! id meshcentral >/dev/null 2>&1; then
  sudo useradd -r -d /opt/meshcentral -s /usr/sbin/nologin meshcentral
fi
sudo mkdir -p /opt/meshcentral/meshcentral-data
sudo chown -R meshcentral:meshcentral /opt/meshcentral

echo "[4/5] Installing official meshcentral package via npm (without sudo)..."
sudo -u meshcentral -H bash -lc 'cd /opt/meshcentral && npm install meshcentral --no-audit --no-fund'

echo "[5/5] Writing loopback-only config.json and systemd unit..."
sudo cp "${SCRIPT_DIR}/config.sample.json" /opt/meshcentral/meshcentral-data/config.json
sudo chown -R meshcentral:meshcentral /opt/meshcentral/meshcentral-data

cat <<'EOF' | sudo tee /etc/systemd/system/meshcentral.service >/dev/null
[Unit]
Description=MeshCentral Server (Isolated Loopback Lab)
After=network.target

[Service]
Type=simple
User=meshcentral
Group=meshcentral
WorkingDirectory=/opt/meshcentral
ExecStart=/usr/bin/node /opt/meshcentral/node_modules/meshcentral
Restart=on-failure
RestartSec=5
AmbientCapabilities=CAP_NET_BIND_SERVICE
CapabilityBoundingSet=CAP_NET_BIND_SERVICE
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now meshcentral.service
echo "MeshCentral service started. Run ./verify.sh to confirm loopback-only listeners."
