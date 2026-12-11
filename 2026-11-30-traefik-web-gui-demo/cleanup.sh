#!/usr/bin/env bash
set -euo pipefail

# Stop Traefik Proxy and sample containers cleanly without deleting the VM or its disks.
LAB_DIR="${LAB_DIR:-$HOME/traefik-lab}"

echo "Stopping Traefik Proxy lab containers in $LAB_DIR..."
cd "$LAB_DIR"
sudo docker compose down
echo ""
echo "Remaining listeners on ports 80 / 8080:"
ss -tlnH | grep -E ':(80|8080)\s' || echo "  (none - ports 80 and 8080 closed)"
echo ""
echo "Docker containers:"
sudo docker ps -a --format "table {{.Names}}\t{{.Status}}"
echo "Cleanup complete. Stop the Hyper-V VM from the host without deleting it."
