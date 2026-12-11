#!/usr/bin/env bash
set -euo pipefail

LAB_DIR="${LAB_DIR:-$HOME/beszel-lab}"
cd "$LAB_DIR"

echo "=== 1. Official Beszel container status and versions ==="
sudo docker compose ps
echo -n "Hub binary version: "
sudo docker exec beszel /beszel --version
if sudo docker ps --format '{{.Names}}' | grep -qx 'beszel-agent'; then
  echo -n "Agent binary version: "
  sudo docker exec beszel-agent /agent --version
fi

echo ""
echo "=== 2. Hub health endpoint on loopback (http://127.0.0.1:18090/api/health) ==="
curl -fsS http://127.0.0.1:18090/api/health
echo ""

echo ""
echo "=== 3. Verify loopback-only Beszel listeners (no 0.0.0.0:8090 or 0.0.0.0:18090 or 45876) ==="
ss -tulpn | grep -E '18090|8090|45876' || true

if ss -tulpn | grep -E '(0\.0\.0\.0|\*|\[::\]):(8090|18090|45876)\b' >/dev/null; then
  echo "FAIL: Found non-loopback Beszel listener!"
  exit 1
fi

if ! ss -tulpn | grep -E '127\.0\.0\.1:18090\b' >/dev/null; then
  echo "FAIL: Expected 127.0.0.1:18090 listener not found!"
  exit 1
fi
echo "PASS: Beszel hub is bound strictly to 127.0.0.1:18090 (loopback only)."

echo ""
echo "=== 4. Verify local Unix socket for agent ==="
if [ -S "$LAB_DIR/beszel_socket/beszel.sock" ]; then
  ls -la "$LAB_DIR/beszel_socket/beszel.sock"
  echo "PASS: Local Unix socket /beszel_socket/beszel.sock is active."
else
  echo "NOTE: Agent Unix socket not yet created (expected before agent is started with UI key/token)."
fi

echo ""
echo "=== 5. Verify mode-600 permissions on .env ==="
if [ -f "$LAB_DIR/.env" ]; then
  stat -c '%a %n' "$LAB_DIR/.env"
fi
