#!/usr/bin/env bash
# Official HashiCorp Vault Linux install + loopback-only UI configuration on Ubuntu 24.04 LTS.
# Source: https://developer.hashicorp.com/vault/install
#         https://developer.hashicorp.com/vault/docs/configuration/ui
#         https://developer.hashicorp.com/vault/docs/configuration/listener/tcp
set -euo pipefail

echo "[1/5] Installing prerequisite packages..."
sudo apt-get update -y
sudo apt-get install -y wget gpg lsb-release jq curl ca-certificates

echo "[2/5] Adding official HashiCorp GPG key and APT repository..."
wget -qO- https://apt.releases.hashicorp.com/gpg | \
  sudo gpg --dearmor --yes -o /usr/share/keyrings/hashicorp-archive-keyring.gpg

UBUNTU_CODENAME="$(grep -oP '(?<=UBUNTU_CODENAME=).*' /etc/os-release || lsb_release -cs)"
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com ${UBUNTU_CODENAME} main" | \
  sudo tee /etc/apt/sources.list.d/hashicorp.list >/dev/null

echo "[3/5] Installing official HashiCorp Vault package..."
sudo apt-get update -y
sudo apt-get install -y vault

echo "[4/5] Writing loopback-only /etc/vault.d/vault.hcl with UI enabled..."
sudo mkdir -p /opt/vault/data /etc/vault.d
sudo chown -R vault:vault /opt/vault/data

sudo tee /etc/vault.d/vault.hcl >/dev/null <<'EOF'
# HashiCorp Vault server configuration - isolated local lab only
# Loopback-only listener with official Web UI enabled.

ui = true
disable_mlock = true

storage "raft" {
  path    = "/opt/vault/data"
  node_id = "vault-lab-1"
}

listener "tcp" {
  address     = "127.0.0.1:8200"
  tls_disable = 1
}

api_addr     = "http://127.0.0.1:8200"
cluster_addr = "http://127.0.0.1:8201"
EOF

sudo chown vault:vault /etc/vault.d/vault.hcl
sudo chmod 0640 /etc/vault.d/vault.hcl

echo "[5/5] Enabling and starting vault.service..."
sudo systemctl daemon-reload
sudo systemctl enable --now vault.service

sleep 2
vault version
echo "Vault installed and bound strictly to 127.0.0.1:8200 with ui = true."
echo "Next: initialize and unseal Vault, storing keys in a mode-600 file excluded by .gitignore."
