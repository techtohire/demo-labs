#!/usr/bin/env bash
set -euo pipefail

# Stops Semaphore UI containers cleanly without deleting the VM, VHDX, or Docker volumes.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "Stopping Semaphore UI service (preserving volumes and VM)..."
sudo docker compose stop
sudo docker ps -a --filter "name=semaphore-ui-lab" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}"
echo "Semaphore UI stopped. You can now stop the VM from the host without deleting it."
