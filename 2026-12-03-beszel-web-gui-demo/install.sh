#!/usr/bin/env bash
set -euo pipefail

LAB_DIR="${LAB_DIR:-$HOME/beszel-lab}"
mkdir -p "$LAB_DIR"
cd "$LAB_DIR"

echo "=== Step 1: Install Docker Engine + Compose plugin (Ubuntu 24.04 LTS) ==="
if ! command -v docker >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y ca-certificates curl
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
    $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
    sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  sudo usermod -aG docker "$USER" || true
fi

docker --version
docker compose version

echo "=== Step 2: Prepare loopback-only Beszel compose file and mode-600 .env ==="
if [ ! -f "$LAB_DIR/.env" ]; then
  cat > "$LAB_DIR/.env" <<'EOF'
BESZEL_AGENT_TOKEN=PENDING_WEB_UI_TOKEN
BESZEL_AGENT_KEY=PENDING_WEB_UI_PUBLIC_KEY
EOF
  chmod 600 "$LAB_DIR/.env"
fi

if [ ! -f "$LAB_DIR/docker-compose.yml" ]; then
  cat > "$LAB_DIR/docker-compose.yml" <<'EOF'
services:
  beszel:
    image: henrygd/beszel:latest
    container_name: beszel
    restart: unless-stopped
    environment:
      APP_URL: http://127.0.0.1:18090
    ports:
      - "127.0.0.1:18090:8090"
    volumes:
      - ./beszel_data:/beszel_data
      - ./beszel_socket:/beszel_socket
    healthcheck:
      test: ["CMD", "/beszel", "health", "--url", "http://localhost:8090"]
      interval: 120s
      start_period: 10s
      timeout: 5s

  beszel-agent:
    image: henrygd/beszel-agent:latest
    container_name: beszel-agent
    restart: unless-stopped
    network_mode: host
    cap_add:
      - NET_RAW
    volumes:
      - ./beszel_agent_data:/var/lib/beszel-agent
      - ./beszel_socket:/beszel_socket
      - /var/run/docker.sock:/var/run/docker.sock:ro
    environment:
      LISTEN: /beszel_socket/beszel.sock
      HUB_URL: http://127.0.0.1:18090
      TOKEN: ${BESZEL_AGENT_TOKEN}
      KEY: "${BESZEL_AGENT_KEY}"
    healthcheck:
      test: ["CMD", "/agent", "health"]
      interval: 120s
      start_period: 10s
      timeout: 5s
EOF
fi

echo "=== Step 3: Pull official Beszel images and start the hub ==="
sudo docker compose pull
sudo docker compose up -d beszel
sleep 4
sudo docker compose ps
echo "Hub version:"
sudo docker exec beszel /beszel --version || true
echo "Agent image version:"
sudo docker run --rm --entrypoint /agent henrygd/beszel-agent:latest --version || true
echo "Ready! Open http://127.0.0.1:18090 via your loopback SSH tunnel."
