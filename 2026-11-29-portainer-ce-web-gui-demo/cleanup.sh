#!/usr/bin/env bash
set -euo pipefail

echo "Stopping any demo nginx container if present..."
docker rm -f lab-nginx >/dev/null 2>&1 || true

echo "Removing custom lab-bridge network if present..."
docker network rm lab-bridge >/dev/null 2>&1 || true

echo "Stopping Portainer CE stack (preserving portainer_data volume)..."
docker compose stop

echo "Done. To remove containers and the persistent volume completely, run: docker compose down -v"
echo "Remember to power off your isolated lab VM when finished."
