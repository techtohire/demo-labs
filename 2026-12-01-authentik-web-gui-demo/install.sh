#!/usr/bin/env bash
# Official authentik Docker Compose loopback-only lab installer (Ubuntu 24.04)
# Source: https://docs.goauthentik.io/install-config/install/docker-compose/
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/authentik}"

echo "[1/5] Installing prerequisites (Docker Engine, Compose v2, curl, openssl)..."
sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq curl openssl ca-certificates docker.io docker-compose-v2
sudo systemctl enable --now docker

echo "[2/5] Preparing ${INSTALL_DIR} and downloading official compose.yml..."
sudo mkdir -p "${INSTALL_DIR}"
sudo chown "${USER}:${USER}" "${INSTALL_DIR}"
cd "${INSTALL_DIR}"
curl -fsSL -o compose.yml https://docs.goauthentik.io/compose.yml

echo "[3/5] Generating loopback-only .env (if not present)..."
if [ ! -f .env ]; then
  {
    echo "PG_PASS=$(openssl rand -base64 36 | tr -d '\n')"
    echo "AUTHENTIK_SECRET_KEY=$(openssl rand -base64 60 | tr -d '\n')"
    echo "COMPOSE_PORT_HTTP=127.0.0.1:9000"
    echo "COMPOSE_PORT_HTTPS=127.0.0.1:9443"
    echo "AUTHENTIK_ERROR_REPORTING__ENABLED=false"
  } > .env
  chmod 600 .env
  echo "Created .env with 0600 permissions (loopback-only ports 127.0.0.1:9000 and 127.0.0.1:9443)."
else
  echo "Existing .env kept untouched."
fi

echo "[4/5] Pulling official images and starting authentik stack..."
docker compose pull
docker compose up -d

echo "[5/5] Waiting for authentik readiness on http://127.0.0.1:9000/-/health/ready/ ..."
for i in $(seq 1 90); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:9000/-/health/ready/ || true)
  if [ "$code" = "200" ] || [ "$code" = "204" ]; then
    echo "authentik is ready (HTTP ${code})."
    break
  fi
  sleep 3
done

docker compose ps
echo "Open http://127.0.0.1:9000/ inside the VM (or via SSH local port forward) to complete initial setup."
