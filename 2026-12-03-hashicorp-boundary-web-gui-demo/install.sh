#!/usr/bin/env bash
# Official HashiCorp Boundary Community Edition loopback-only lab installer for Ubuntu 24.04 LTS.
# Sources:
#   https://developer.hashicorp.com/boundary/install
#   https://developer.hashicorp.com/boundary/docs/deploy/self-managed
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run as root (sudo ./install.sh)." >&2
  exit 1
fi

echo "[1/5] Adding official HashiCorp APT repository..."
apt-get update -qq
apt-get install -y -qq wget gpg lsb-release jq postgresql openssl
wget -qO- https://apt.releases.hashicorp.com/gpg | gpg --yes --dearmor -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" \
  > /etc/apt/sources.list.d/hashicorp.list

echo "[2/5] Installing official boundary package..."
apt-get update -qq
apt-get install -y -qq boundary
boundary version

echo "[3/5] Configuring local PostgreSQL database and mode-600 secrets..."
umask 077
mkdir -p /etc/boundary.d
chown boundary:boundary /etc/boundary.d
chmod 750 /etc/boundary.d

PG_PASS="$(openssl rand -hex 20)"
ROOT_KEY="$(openssl rand -base64 32)"
WORKER_KEY="$(openssl rand -base64 32)"
RECOVERY_KEY="$(openssl rand -base64 32)"

sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS boundary;" >/dev/null
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "DROP ROLE IF EXISTS boundary;" >/dev/null
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE USER boundary WITH PASSWORD '${PG_PASS}';" >/dev/null
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE DATABASE boundary OWNER boundary;" >/dev/null

cat > /etc/boundary.d/secrets.env <<EOF
BOUNDARY_PG_URL=postgresql://boundary:${PG_PASS}@127.0.0.1:5432/boundary?sslmode=disable
BOUNDARY_ROOT_KEY=${ROOT_KEY}
BOUNDARY_WORKER_AUTH_KEY=${WORKER_KEY}
BOUNDARY_RECOVERY_KEY=${RECOVERY_KEY}
EOF
chown boundary:boundary /etc/boundary.d/secrets.env
chmod 600 /etc/boundary.d/secrets.env

echo "[4/5] Writing loopback-only /etc/boundary.d/boundary.hcl (mode 600)..."
cat > /etc/boundary.d/boundary.hcl <<EOF
disable_mlock = true

controller {
  name        = "boundary-lab-controller"
  description = "Isolated lab controller on Ubuntu 24.04 LTS"
  database {
    url = "env://BOUNDARY_PG_URL"
  }
}

worker {
  name              = "boundary-lab-worker"
  description       = "Isolated loopback worker on Ubuntu 24.04 LTS"
  public_addr       = "127.0.0.1"
  initial_upstreams = ["127.0.0.1:9201"]
}

listener "tcp" {
  address     = "127.0.0.1:9200"
  purpose     = "api"
  tls_disable = true
}

listener "tcp" {
  address     = "127.0.0.1:9201"
  purpose     = "cluster"
  tls_disable = true
}

listener "tcp" {
  address     = "127.0.0.1:9202"
  purpose     = "proxy"
  tls_disable = true
}

kms "aead" {
  purpose   = "root"
  aead_type = "aes-gcm"
  key       = "${ROOT_KEY}"
  key_id    = "global_root"
}

kms "aead" {
  purpose   = "worker-auth"
  aead_type = "aes-gcm"
  key       = "${WORKER_KEY}"
  key_id    = "global_worker-auth"
}

kms "aead" {
  purpose   = "recovery"
  aead_type = "aes-gcm"
  key       = "${RECOVERY_KEY}"
  key_id    = "global_recovery"
}
EOF
chown boundary:boundary /etc/boundary.d/boundary.hcl
chmod 600 /etc/boundary.d/boundary.hcl

echo "[5/5] Initializing Boundary database and starting systemd service..."
set -a
source /etc/boundary.d/secrets.env
set +a
boundary database init -config /etc/boundary.d/boundary.hcl -format=json > /etc/boundary.d/init.json
chmod 600 /etc/boundary.d/init.json

cat > /etc/systemd/system/boundary.service <<'EOF'
[Unit]
Description=HashiCorp Boundary (Isolated Loopback Lab)
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=simple
User=boundary
Group=boundary
EnvironmentFile=/etc/boundary.d/secrets.env
ExecStart=/usr/bin/boundary server -config=/etc/boundary.d/boundary.hcl
Restart=on-failure
RestartSec=3
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now boundary
echo "Install complete. Initial credentials stored in mode-600 /etc/boundary.d/init.json."
echo "Access the Web UI via SSH loopback tunnel: ssh -N -L 127.0.0.1:9200:127.0.0.1:9200 labadmin@<VM_IP>"
