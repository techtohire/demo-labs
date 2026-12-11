#!/usr/bin/env bash
set -euo pipefail

# Official Traefik Proxy + Docker Engine loopback-only lab installer (Ubuntu 24.04 LTS)
# Official docs: https://doc.traefik.io/traefik/getting-started/docker/

LAB_DIR="${LAB_DIR:-$HOME/traefik-lab}"
AUTH_DIR="$LAB_DIR/auth"
HTPASSWD_FILE="$AUTH_DIR/dashboard.htpasswd"
CREDS_FILE="$AUTH_DIR/lab-dashboard.env"
DASH_USER="${TRAEFIK_DASH_USER:-labadmin}"

echo "[1/5] Installing official Ubuntu Docker Engine, Compose v2, and helper packages..."
sudo apt-get update -y
sudo apt-get install -y docker.io docker-compose-v2 apache2-utils curl jq iproute2

echo "[2/5] Enabling Docker Engine service..."
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER" || true

echo "[3/5] Preparing loopback-only Traefik lab directory at $LAB_DIR..."
mkdir -p "$AUTH_DIR"
chmod 700 "$AUTH_DIR"

if [[ ! -f "$HTPASSWD_FILE" ]]; then
  echo "[4/5] Generating lab-only dashboard credential into mode-600 files..."
  LAB_PASS="$(openssl rand -base64 18 | tr -dc 'A-Za-z0-9' | head -c 20)"
  htpasswd -Bbn "$DASH_USER" "$LAB_PASS" > "$HTPASSWD_FILE"
  chmod 600 "$HTPASSWD_FILE"
  cat > "$CREDS_FILE" <<EOF
TRAEFIK_DASH_USER=$DASH_USER
TRAEFIK_DASH_PASS=$LAB_PASS
EOF
  chmod 600 "$CREDS_FILE"
  unset LAB_PASS
  echo "  -> Credentials saved to mode-600 files under $AUTH_DIR (excluded by .gitignore)."
else
  echo "[4/5] Existing mode-600 dashboard credential file found; keeping it."
fi

echo "[5/5] Starting official Traefik Proxy and loopback whoami sample services..."
cd "$LAB_DIR"
sudo docker compose pull
sudo docker compose up -d
sudo docker compose ps
