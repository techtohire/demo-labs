#!/usr/bin/env bash
set -euo pipefail

# Stop Checkmk Community container cleanly without deleting data volumes or the VM.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== Stopping Checkmk Community container ==="
sudo docker compose stop

echo "=== Confirm container is stopped ==="
sudo docker ps -a --filter "name=^/monitoring$" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}"

echo "=== Confirm loopback ports 8080 and 8000 are closed ==="
ss -tlnp | grep -E ':(8080|8000)\b' || echo "No listeners on ports 8080 or 8000."

echo "Cleanup complete. Volumes preserved; stop the VM from Hyper-V without deleting it."
