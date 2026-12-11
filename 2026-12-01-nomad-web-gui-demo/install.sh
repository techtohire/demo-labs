#!/usr/bin/env bash
set -euo pipefail

# Official HashiCorp Nomad installation on Ubuntu 24.04 LTS (loopback-only lab)
# Sources:
#   https://developer.hashicorp.com/nomad/install
#   https://developer.hashicorp.com/nomad/docs/configuration
#   https://developer.hashicorp.com/nomad/docs/secure

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SECRETS_FILE="${HOME}/.nomad-lab.env"

echo "[1/5] Installing prerequisites and adding HashiCorp official GPG key and APT repository..."
sudo apt-get update -y
sudo apt-get install -y wget gpg coreutils lsb-release curl jq

wget -O - https://apt.releases.hashicorp.com/gpg \
  | sudo gpg --dearmor --yes -o /usr/share/keyrings/hashicorp-archive-keyring.gpg

UBUNTU_CODENAME="$(grep -oP '(?<=UBUNTU_CODENAME=).*' /etc/os-release || lsb_release -cs)"
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com ${UBUNTU_CODENAME} main" \
  | sudo tee /etc/apt/sources.list.d/hashicorp.list >/dev/null

echo "[2/5] Installing official nomad package from HashiCorp APT repository..."
sudo apt-get update -y
sudo apt-get install -y nomad
nomad version

echo "[3/5] Writing loopback-only Nomad configuration with official UI and ACLs enabled..."
sudo mkdir -p /etc/nomad.d /opt/nomad/data
sudo cp "${SCRIPT_DIR}/nomad.hcl" /etc/nomad.d/nomad.hcl
sudo chmod 640 /etc/nomad.d/nomad.hcl

echo "[4/5] Enabling and starting nomad.service via systemd..."
sudo systemctl daemon-reload
sudo systemctl enable nomad
sudo systemctl restart nomad

echo "[5/5] Waiting for Nomad HTTP listener on 127.0.0.1:4646..."
for i in $(seq 1 30); do
  if curl -sS -o /dev/null http://127.0.0.1:4646/v1/status/leader; then
    break
  fi
  sleep 1
done

if [ ! -f "${SECRETS_FILE}" ]; then
  echo "Bootstrapping Nomad ACL management token into mode-600 file (${SECRETS_FILE})..."
  # Wait until leader is elected before ACL bootstrap
  for i in $(seq 1 20); do
    LEADER="$(curl -sS http://127.0.0.1:4646/v1/status/leader | tr -d '"')"
    if [ -n "${LEADER}" ]; then
      break
    fi
    sleep 1
  done
  TOKEN="$(NOMAD_ADDR=http://127.0.0.1:4646 nomad acl bootstrap -json | jq -r '.SecretID')"
  umask 077
  {
    echo "NOMAD_ADDR=http://127.0.0.1:4646"
    echo "NOMAD_TOKEN=${TOKEN}"
  } > "${SECRETS_FILE}"
  chmod 600 "${SECRETS_FILE}"
  unset TOKEN
  echo "ACL bootstrap complete. Token saved to ${SECRETS_FILE} (mode 600; not printed)."
else
  echo "Existing mode-600 secrets file found at ${SECRETS_FILE}; skipping ACL bootstrap."
fi

echo "Done. Nomad is running on http://127.0.0.1:4646/ui/"
