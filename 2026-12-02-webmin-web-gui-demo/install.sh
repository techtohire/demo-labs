#!/usr/bin/env bash
set -euo pipefail

# Official Webmin installation + loopback-only hardening for Ubuntu 24.04 LTS.
# Source: https://webmin.com/download/ and https://webmin.com/docs/modules/webmin-configuration/

WEBMIN_BIND_IP="${WEBMIN_BIND_IP:-127.0.0.1}"
WEBMIN_PORT="${WEBMIN_PORT:-10000}"
WEBMIN_ALLOW_IP="${WEBMIN_ALLOW_IP:-127.0.0.1}"

echo "[1/4] Downloading official Webmin repository setup script..."
curl -fsSL -o /tmp/webmin-setup-repo.sh \
  https://raw.githubusercontent.com/webmin/webmin/master/webmin-setup-repo.sh

echo "[2/4] Configuring Webmin GPG key and stable APT repository..."
sudo sh /tmp/webmin-setup-repo.sh --force

echo "[3/4] Installing official Webmin package..."
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y webmin --install-recommends

echo "[4/4] Binding Webmin strictly to ${WEBMIN_BIND_IP}:${WEBMIN_PORT} (loopback-only)..."
if [ ! -f /etc/webmin/miniserv.conf.orig ]; then
  sudo cp /etc/webmin/miniserv.conf /etc/webmin/miniserv.conf.orig
fi

sudo sed -i '/^bind=/d; /^ipv6=/d; /^allow=/d; /^listen=/d; /^sockets=/d; /^port=/d' /etc/webmin/miniserv.conf
cat <<EOF | sudo tee -a /etc/webmin/miniserv.conf >/dev/null
port=${WEBMIN_PORT}
bind=${WEBMIN_BIND_IP}
ipv6=0
allow=${WEBMIN_ALLOW_IP}
EOF

sudo systemctl restart webmin
sleep 3

echo "Installed version: $(dpkg-query -W -f='${Package} ${Version}\n' webmin)"
echo "Run ./verify.sh to confirm loopback-only binding."
