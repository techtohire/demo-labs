#!/usr/bin/env bash
set -euo pipefail

# Official HashiCorp Consul installation for Ubuntu 24.04 LTS (loopback-only lab)
# Sources:
#   https://developer.hashicorp.com/consul/install
#   https://developer.hashicorp.com/consul/docs/fundamentals/install
#   https://developer.hashicorp.com/consul/docs/reference/agent/configuration-file
#   https://developer.hashicorp.com/consul/docs/secure

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${LAB_DIR}/.env"

echo "[1/6] Installing prerequisite packages..."
sudo apt-get update -qq
sudo apt-get install -y -qq gnupg curl lsb-release dnsutils jq

echo "[2/6] Adding official HashiCorp GPG key and APT repository..."
curl -fsSL https://apt.releases.hashicorp.com/gpg \
  | sudo gpg --dearmor --yes -o /usr/share/keyrings/hashicorp-archive-keyring.gpg

CODENAME="$(grep -oP '(?<=UBUNTU_CODENAME=).*' /etc/os-release || lsb_release -cs)"
ARCH="$(dpkg --print-architecture)"
echo "deb [arch=${ARCH} signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com ${CODENAME} main" \
  | sudo tee /etc/apt/sources.list.d/hashicorp.list >/dev/null

echo "[3/6] Installing official HashiCorp Consul package..."
sudo apt-get update -qq
sudo apt-get install -y -qq consul
consul version

echo "[4/6] Generating loopback-only Consul configuration and mode-600 gossip key..."
sudo install -d -o consul -g consul -m 0750 /etc/consul.d
sudo install -d -o consul -g consul -m 0750 /opt/consul

GOSSIP_KEY="$(consul keygen)"
umask 077
printf 'encrypt = "%s"\n' "${GOSSIP_KEY}" | sudo tee /etc/consul.d/gossip.hcl >/dev/null
sudo chown consul:consul /etc/consul.d/gossip.hcl
sudo chmod 0600 /etc/consul.d/gossip.hcl

sudo tee /etc/consul.d/consul.hcl >/dev/null <<'EOF'
datacenter       = "dc1"
node_name        = "consul-lab-01"
data_dir         = "/opt/consul"
server           = true
bootstrap_expect = 1

# Strict loopback-only binding for isolated lab safety
bind_addr   = "127.0.0.1"
client_addr = "127.0.0.1"

addresses {
  http = "127.0.0.1"
  dns  = "127.0.0.1"
  grpc = "127.0.0.1"
}

ui_config {
  enabled = true
}

acl {
  enabled                  = true
  default_policy           = "deny"
  enable_token_persistence = true
}

enable_local_script_checks = false
enable_script_checks       = false
EOF
sudo chown consul:consul /etc/consul.d/consul.hcl
sudo chmod 0640 /etc/consul.d/consul.hcl

echo "[5/6] Validating configuration and starting consul.service..."
sudo -u consul consul validate /etc/consul.d
sudo mkdir -p /etc/systemd/system/consul.service.d
sudo tee /etc/systemd/system/consul.service.d/override.conf >/dev/null <<'EOF'
[Service]
Type=simple
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now consul

for _ in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8500/v1/status/leader 2>/dev/null | grep -q '127.0.0.1:8300'; then
    break
  fi
  sleep 1
done

echo "[6/6] Bootstrapping ACLs into mode-600 .env (secret values suppressed)..."
export CONSUL_HTTP_ADDR="http://127.0.0.1:8500"
umask 077
if [ ! -f "${ENV_FILE}" ]; then
  BOOTSTRAP_JSON="$(consul acl bootstrap -format=json)"
  BOOTSTRAP_TOKEN="$(printf '%s' "${BOOTSTRAP_JSON}" | jq -r '.SecretID')"
  cat > "${ENV_FILE}" <<EOF
CONSUL_DATACENTER=dc1
CONSUL_NODE_NAME=consul-lab-01
CONSUL_HTTP_ADDR=http://127.0.0.1:8500
CONSUL_DNS_PORT=8600
CONSUL_GOSSIP_KEY=${GOSSIP_KEY}
CONSUL_HTTP_TOKEN=${BOOTSTRAP_TOKEN}
EOF
  chmod 0600 "${ENV_FILE}"
  CONSUL_HTTP_TOKEN="${BOOTSTRAP_TOKEN}" consul acl set-agent-token agent "${BOOTSTRAP_TOKEN}" >/dev/null
  echo "ACL bootstrap complete. Credentials saved to mode-600 ${ENV_FILE}."
else
  echo "Existing ${ENV_FILE} found; skipping ACL bootstrap."
fi

echo "Consul installation and loopback-only configuration complete."
