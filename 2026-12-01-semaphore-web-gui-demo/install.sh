#!/usr/bin/env bash
set -euo pipefail

# Official Semaphore UI (Ansible Semaphore) lab installer for Ubuntu 24.04 LTS
# Sources:
#   https://semaphoreui.com/docs/admin-guide/installation/docker
#   https://docs.docker.com/engine/install/ubuntu/

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== [1/4] Checking Docker Engine installation ==="
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y ca-certificates curl gnupg
  sudo install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
  sudo chmod a+r /etc/apt/keyrings/docker.gpg
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  sudo usermod -aG docker "$USER" || true
  sudo systemctl enable --now docker
else
  echo "Docker Engine already installed: $(docker --version)"
fi

echo "=== [2/4] Generating mode-600 .env credentials (not printed) ==="
if [[ ! -f .env ]]; then
  umask 077
  GEN_PASS="$(openssl rand -base64 24 | tr -dc 'A-Za-z0-9' | head -c 20)"
  GEN_KEY="$(openssl rand -base64 32)"
  cat > .env <<EOF
SEMAPHORE_IMAGE_TAG=v2.20.24
SEMAPHORE_DB_DIALECT=sqlite
SEMAPHORE_DB_PATH=/var/lib/semaphore
SEMAPHORE_PLAYBOOK_PATH=/tmp/semaphore/
SEMAPHORE_ADMIN=admin
SEMAPHORE_ADMIN_NAME=Lab Admin
SEMAPHORE_ADMIN_EMAIL=admin@localhost
SEMAPHORE_ADMIN_PASSWORD=${GEN_PASS}
SEMAPHORE_ACCESS_KEY_ENCRYPTION=${GEN_KEY}
EOF
  chmod 600 .env
  echo "Created .env with mode 600 (credentials hidden)."
else
  chmod 600 .env
  echo "Existing .env kept with mode 600."
fi

echo "=== [3/4] Initializing local read-only Git playbook repository ==="
if [[ ! -d playbooks-repo/.git ]]; then
  mkdir -p playbooks-repo
  cp -f playbooks/*.yml playbooks-repo/
  git -C playbooks-repo init -b main >/dev/null
  git -C playbooks-repo config user.name "Semaphore Lab"
  git -C playbooks-repo config user.email "lab@localhost"
  git -C playbooks-repo add .
  git -C playbooks-repo commit -m "Initial safe loopback playbook" >/dev/null
  chmod -R a+rX playbooks-repo
  echo "Local playbook Git repository initialized at ${SCRIPT_DIR}/playbooks-repo"
else
  echo "Local playbook Git repository already initialized."
fi

echo "=== [4/4] Pulling official semaphoreui/semaphore image and starting service ==="
sudo docker compose pull
sudo docker compose up -d

echo "Waiting for Semaphore UI on http://127.0.0.1:3000/api/ping ..."
for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:3000/api/ping >/dev/null 2>&1; then
    echo "Semaphore UI is healthy on http://127.0.0.1:3000"
    break
  fi
  sleep 2
done
