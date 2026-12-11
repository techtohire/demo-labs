#!/usr/bin/env bash
set -euo pipefail

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$LAB_DIR"

echo "==> Installing prerequisites and official Docker Engine (if needed)"
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq ca-certificates curl gnupg jq openssl
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -qq
  sudo apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-compose-plugin
  sudo usermod -aG docker "$USER" || true
else
  sudo apt-get update -qq
  sudo apt-get install -y -qq jq openssl curl
fi

echo "==> Generating lab-only secrets in mode-600 secrets.env (never printed)"
umask 077
if [ ! -f "$LAB_DIR/secrets.env" ]; then
  AUTH_SECRET="$(openssl rand -base64 32 | tr -d '\n')"
  ENC_KEY="$(openssl rand -base64 32 | tr -d '\n')"
  ADMIN_PASS="$(openssl rand -base64 18 | tr -dc 'A-Za-z0-9' | head -c 20)"
  cat > "$LAB_DIR/secrets.env" <<EOF
NB_AUTH_SECRET=${AUTH_SECRET}
NB_STORE_ENCRYPTION_KEY=${ENC_KEY}
NB_ADMIN_EMAIL=admin@lab.internal
NB_ADMIN_PASSWORD=${ADMIN_PASS}
EOF
  chmod 600 "$LAB_DIR/secrets.env"
fi

# shellcheck disable=SC1091
source "$LAB_DIR/secrets.env"

echo "==> Rendering config.yaml (mode 600) and dashboard.env (mode 600)"
cat > "$LAB_DIR/config.yaml" <<EOF
server:
  listenAddress: ":80"
  exposedAddress: "http://127.0.0.1:18080"
  stunPorts:
    - 3478
  metricsPort: 9090
  healthcheckAddress: ":9000"
  logLevel: "info"
  logFile: "console"
  dataDir: "/var/lib/netbird"
  authSecret: "${NB_AUTH_SECRET}"
  auth:
    issuer: "http://127.0.0.1:18080/oauth2"
    localAuthDisabled: false
    signKeyRefreshEnabled: true
    dashboardRedirectURIs:
      - "http://127.0.0.1:18080/nb-auth"
      - "http://127.0.0.1:18080/nb-silent-auth"
    cliRedirectURIs:
      - "http://localhost:53000/"
  store:
    engine: "sqlite"
    encryptionKey: "${NB_STORE_ENCRYPTION_KEY}"
  activityStore:
    engine: "sqlite"
  authStore:
    engine: "sqlite3"
EOF
chmod 600 "$LAB_DIR/config.yaml"

cp "$LAB_DIR/dashboard.env.sample" "$LAB_DIR/dashboard.env"
chmod 600 "$LAB_DIR/dashboard.env"

echo "==> Pulling official NetBird self-hosted images"
sudo docker compose pull

echo "==> Starting official NetBird stack (loopback-only listeners)"
sudo docker compose up -d

echo "==> Waiting for embedded OIDC discovery and dashboard on 127.0.0.1:18080"
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:18080/oauth2/.well-known/openid-configuration >/dev/null 2>&1 && \
     curl -fsS http://127.0.0.1:18080/ >/dev/null 2>&1; then
    echo "NetBird OIDC discovery and dashboard are ready."
    break
  fi
  sleep 2
done

echo "==> Installed official NetBird versions:"
sudo docker exec netbird-server netbird-server version 2>/dev/null || sudo docker inspect --format '{{.Config.Image}} {{.Id}}' netbird-server
sudo docker compose ps
