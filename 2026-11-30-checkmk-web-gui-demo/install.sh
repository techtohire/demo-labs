#!/usr/bin/env bash
set -euo pipefail

# Official Checkmk Community install inside an isolated Ubuntu 24.04 LTS VM
# Docs: https://docs.checkmk.com/latest/en/introduction_docker.html

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== 1. Check Ubuntu environment ==="
lsb_release -ds || true
uname -sr

echo "=== 2. Install Docker Engine and Compose plugin (Ubuntu official repo) ==="
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update
  sudo apt-get install -y docker.io docker-compose-v2
  sudo systemctl enable --now docker
fi
docker --version
docker compose version

echo "=== 3. Generate lab-only Checkmk password into mode-600 .env (never echoed) ==="
if [ ! -f .env ]; then
  umask 077
  printf 'CMK_PASSWORD=%s\n' "$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 20)" > .env
  chmod 600 .env
  echo "Created mode-600 .env with a generated lab-only password."
else
  chmod 600 .env
  echo "Existing .env kept with mode 600."
fi
ls -l .env

echo "=== 4. Pull and start official Checkmk Community on loopback only ==="
sudo docker compose pull
sudo docker compose up -d

echo "=== 5. Wait for Checkmk site 'cmk' web GUI on 127.0.0.1:8080 ==="
for i in $(seq 1 90); do
  code="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/cmk/check_mk/login.py || true)"
  if [ "$code" = "200" ]; then
    echo "Checkmk web GUI is ready on http://127.0.0.1:8080/cmk/ (HTTP 200)."
    exit 0
  fi
  sleep 2
done

echo "Timed out waiting for Checkmk web GUI on 127.0.0.1:8080." >&2
exit 1
