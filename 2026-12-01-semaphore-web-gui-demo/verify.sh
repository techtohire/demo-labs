#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== [1/5] Docker Engine & Compose versions ==="
docker --version
docker compose version

echo "=== [2/5] Running Semaphore UI container & official image ==="
sudo docker ps --filter "name=semaphore-ui-lab" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"
sudo docker exec semaphore-ui-lab semaphore version

echo "=== [3/5] Verifying loopback-only listener on port 3000 ==="
LISTENERS="$(ss -tlnp 2>/dev/null | grep ':3000' || true)"
echo "$LISTENERS"
if echo "$LISTENERS" | grep -qE '0\.0\.0\.0:3000|\*:3000|\[::\]:3000'; then
  echo "FAIL: Port 3000 is exposed on a non-loopback address!"
  exit 1
fi
if ! echo "$LISTENERS" | grep -q '127\.0\.0\.1:3000'; then
  echo "FAIL: Port 3000 is not listening on 127.0.0.1!"
  exit 1
fi
echo "PASS: Port 3000 is strictly bound to 127.0.0.1 only."

echo "=== [4/5] Verifying .env file permissions ==="
PERM="$(stat -c '%a' .env)"
echo ".env mode: ${PERM}"
if [[ "$PERM" != "600" ]]; then
  echo "FAIL: .env permissions must be 600."
  exit 1
fi
echo "PASS: .env is mode 600."

echo "=== [5/5] Verifying HTTP health endpoint on 127.0.0.1:3000 ==="
HTTP_CODE="$(curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:3000/api/ping)"
echo "GET http://127.0.0.1:3000/api/ping -> HTTP ${HTTP_CODE}"
if [[ "$HTTP_CODE" != "200" ]]; then
  echo "FAIL: Unexpected HTTP status ${HTTP_CODE}"
  exit 1
fi
echo "ALL CHECKS PASSED."
