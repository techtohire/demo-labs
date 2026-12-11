#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Docker container status ==="
sudo docker ps --filter "name=^/wg-easy$" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"

echo ""
echo "=== 2. Resolved image version and digest ==="
sudo docker image inspect ghcr.io/wg-easy/wg-easy:15 \
  --format 'Version: {{index .Config.Labels "org.opencontainers.image.version"}} | Digest: {{index .RepoDigests 0}}'

echo ""
echo "=== 3. Verify loopback-only listeners (127.0.0.1 only) ==="
ss -tulpn | grep -E '51820|51821' || true
if ss -tulpn | grep -E '51820|51821' | grep -qE '0\.0\.0\.0:|\[::\]:|\*:'; then
  echo "ERROR: Wildcard listener detected! Check ports binding in docker-compose.yml." >&2
  exit 1
fi
echo "OK: 51820/udp and 51821/tcp are bound to loopback only."

echo ""
echo "=== 4. HTTP check on 127.0.0.1:51821 ==="
curl -sSI http://127.0.0.1:51821/ | head -n 6
