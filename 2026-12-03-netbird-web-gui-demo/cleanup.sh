#!/usr/bin/env bash
set -euo pipefail

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$LAB_DIR"

echo "==> Stopping official NetBird containers (preserving volumes and VM)"
sudo docker compose stop
sudo docker compose ps -a
echo "NetBird services stopped cleanly. Stop the VM from the Hyper-V host without deleting it."
