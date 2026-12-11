#!/usr/bin/env bash
# Official HashiCorp Nomad install and loopback-only configuration for Ubuntu 24.04 LTS.
# Source: https://developer.hashicorp.com/nomad/install
set -euo pipefail

echo "==> Installing prerequisites..."
sudo apt-get update -qq
sudo apt-get install -y wget gpg coreutils jq lsb-release python3

echo "==> Adding official HashiCorp APT repository..."
wget -qO- https://apt.releases.hashicorp.com/gpg \
  | sudo gpg --yes --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" \
  | sudo tee /etc/apt/sources.list.d/hashicorp.list

echo "==> Installing Nomad..."
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y nomad
nomad version

echo "==> Writing loopback-only Nomad configuration (/etc/nomad.d/nomad.hcl)..."
sudo mkdir -p /etc/nomad.d /opt/nomad/data /opt/nomad-demo
cat <<'EOF' | sudo tee /etc/nomad.d/nomad.hcl >/dev/null
datacenter = "dc1"
data_dir   = "/opt/nomad/data"
bind_addr  = "127.0.0.1"

advertise {
  http = "127.0.0.1"
  rpc  = "127.0.0.1"
  serf = "127.0.0.1"
}

server {
  enabled          = true
  bootstrap_expect = 1
}

client {
  enabled           = true
  network_interface = "lo"
}

plugin "raw_exec" {
  config {
    enabled = true
  }
}

ui {
  enabled = true
}
EOF

if [ -f "$(dirname "$0")/web_service.py" ]; then
  sudo cp "$(dirname "$0")/web_service.py" /opt/nomad-demo/web_service.py
  sudo chmod +x /opt/nomad-demo/web_service.py
fi

echo "==> Enabling and starting nomad.service..."
sudo systemctl enable --now nomad
sleep 4
sudo systemctl status nomad --no-pager | head -n 12
echo "==> Done. Nomad Web UI is available on http://127.0.0.1:4646/ui"
