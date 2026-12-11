#!/usr/bin/env bash
# Stop authentik services cleanly without deleting volumes, data, or the VM.
set -euo pipefail

INSTALL_DIR="${INSTALL_DIR:-/opt/authentik}"
cd "${INSTALL_DIR}"

echo "Stopping loopback test app (if running)..."
pkill -f loopback_test_app.py 2>/dev/null || true

echo "Stopping authentik Docker Compose services (preserving database volume and VM)..."
docker compose stop

echo ""
echo "Container state after stop:"
docker compose ps -a --format "table {{.Name}}\t{{.Status}}"

echo ""
echo "Confirming ports 9000 and 9443 are no longer listening:"
ss -tlnp | grep -E ':(9000|9443)\b' || echo "No listeners on 9000/9443."

echo ""
echo "Cleanup complete. Services stopped; database volume and Ubuntu VM remain intact."
