#!/usr/bin/env bash
set -euo pipefail

LAB_DIR="${LAB_DIR:-$HOME/beszel-lab}"
cd "$LAB_DIR"

echo "=== Stopping Beszel hub and agent containers (preserving VM and lab data) ==="
sudo docker compose stop
sudo docker compose ps -a
echo "Done. Containers are stopped. Stop the VM from Hyper-V without deleting it."
