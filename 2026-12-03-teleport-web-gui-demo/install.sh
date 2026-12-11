#!/usr/bin/env bash
set -euo pipefail

# Official Teleport Community Edition self-hosted installation on Ubuntu 24.04 LTS
# Source: https://goteleport.com/docs/installation/linux/
# Binds all Teleport services strictly to 127.0.0.1 (loopback-only lab).

TELEPORT_PKG="teleport"
TELEPORT_VERSION="v18"
TELEPORT_CHANNEL="stable/${TELEPORT_VERSION}"
LAB_USER="${LAB_USER:-labuser}"
SECRETS_FILE="${SECRETS_FILE:-/root/.teleport-lab-secrets}"

echo "=== [1/6] Checking OS release ==="
# shellcheck disable=SC1091
. /etc/os-release
echo "Detected: ${NAME} ${VERSION_ID} (${ID} ${VERSION_CODENAME})"

echo "=== [2/6] Configuring official Teleport APT repository ==="
sudo mkdir -p /etc/apt/keyrings
sudo curl -fsSL https://apt.releases.teleport.dev/gpg \
  -o /etc/apt/keyrings/teleport-archive-keyring.asc

echo "deb [signed-by=/etc/apt/keyrings/teleport-archive-keyring.asc] https://apt.releases.teleport.dev/${ID} ${VERSION_CODENAME} ${TELEPORT_CHANNEL}" \
  | sudo tee /etc/apt/sources.list.d/teleport.list > /dev/null

echo "=== [3/6] Installing official ${TELEPORT_PKG} package ==="
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${TELEPORT_PKG}"
teleport version

echo "=== [4/6] Generating lab self-signed TLS certificate for localhost ==="
sudo mkdir -p /var/lib/teleport
if [ ! -f /var/lib/teleport/lab-tls.key ] || [ ! -f /var/lib/teleport/lab-tls.crt ]; then
  sudo openssl req -x509 -newkey rsa:2048 -nodes -days 30 \
    -keyout /var/lib/teleport/lab-tls.key \
    -out /var/lib/teleport/lab-tls.crt \
    -subj "/CN=localhost" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" 2>/dev/null
  sudo chmod 600 /var/lib/teleport/lab-tls.key
fi

echo "=== [5/6] Writing loopback-only /etc/teleport.yaml ==="
sudo tee /etc/teleport.yaml > /dev/null <<'EOF'
version: v3
teleport:
  nodename: teleport-lab
  data_dir: /var/lib/teleport
  log:
    output: stderr
    severity: INFO
    format:
      output: text

auth_service:
  enabled: true
  listen_addr: 127.0.0.1:3025
  cluster_name: teleport-lab.local
  proxy_listener_mode: multiplex
  authentication:
    type: local
    second_factor: otp

ssh_service:
  enabled: true
  listen_addr: 127.0.0.1:3022
  labels:
    env: lab
    role: network-node
    os: ubuntu-24-04

proxy_service:
  enabled: true
  web_listen_addr: 127.0.0.1:3080
  public_addr: localhost:3080
  https_keypairs:
    - key_file: /var/lib/teleport/lab-tls.key
      cert_file: /var/lib/teleport/lab-tls.crt
EOF
sudo chmod 600 /etc/teleport.yaml

echo "=== [6/6] Starting teleport.service and creating local lab user ==="
sudo systemctl enable --now teleport
for i in $(seq 1 30); do
  if sudo tctl status >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

sudo tctl status

# Create local user if not already present; keep invite link in mode-600 file
if ! sudo tctl users ls 2>/dev/null | grep -qw "${LAB_USER}"; then
  sudo touch "${SECRETS_FILE}"
  sudo chmod 600 "${SECRETS_FILE}"
  sudo tctl users add "${LAB_USER}" --roles=editor,access --logins=labadmin,ubuntu \
    | sudo tee "${SECRETS_FILE}" > /dev/null
  echo "Created local user '${LAB_USER}'. Registration link saved privately to ${SECRETS_FILE} (mode 600)."
else
  echo "Local user '${LAB_USER}' already exists."
fi

echo "=== Install complete. Run ./verify.sh next. ==="
