#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Docker Engine & Compose versions (apt install, no snap) ==="
docker --version
docker compose version
if command -v snap >/dev/null 2>&1 && snap list 2>/dev/null | grep -qi '^docker '; then
  echo "WARNING: Docker snap package detected. Use official Docker Engine apt packages instead."
  exit 1
else
  echo "Snap check: OK (no Docker snap installed)"
fi

echo ""
echo "=== 2. Portainer container status & published ports ==="
docker ps --filter "name=^/portainer$" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"

echo ""
echo "=== 3. Verify 127.0.0.1:9443 loopback-only binding ==="
ss -tln | grep ':9443' || { echo "ERROR: Port 9443 not listening"; exit 1; }
if ss -tln | grep -E '0\.0\.0\.0:9443|\*:9443|\[::\]:9443'; then
  echo "ERROR: Port 9443 is bound to a non-loopback address!"
  exit 1
fi
if ss -tln | grep -E ':8000|:9000'; then
  echo "WARNING: Port 8000 or 9000 is listening on the host; omit both for this lab."
fi

echo ""
echo "=== 4. Portainer API status (resolved version) ==="
curl -sk https://127.0.0.1:9443/api/system/status
echo ""

echo ""
echo "=== 5. First-boot setup_token check (redacted) ==="
if docker logs portainer 2>&1 | grep -q 'setup_token='; then
  echo "setup_token= line found in container logs. Retrieve locally with:"
  echo "  docker logs portainer 2>&1 | grep -E 'setup_token='"
  echo "Complete first-admin setup within 5 minutes (or run: docker restart portainer)."
else
  echo "No setup_token= line in current logs (instance may already be initialized)."
fi
