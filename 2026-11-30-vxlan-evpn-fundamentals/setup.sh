#!/usr/bin/env bash
# Idempotent host-side setup script for the VXLAN Packet Dissection Lab.
# Builds/starts both containers and configures the static kernel VXLAN tunnel (VNI 10100, UDP 4789).
set -euo pipefail

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${LAB_DIR}"

echo "==> Starting static VXLAN lab containers..."
docker compose up -d --build

echo "==> Configuring vtep1 (underlay 172.30.10.11, overlay 10.100.0.11/24)..."
docker compose exec -T vtep1 bash /scripts/configure-vtep.sh \
  172.30.10.11 172.30.10.12 10.100.0.11/24 02:00:00:00:01:11

echo "==> Configuring vtep2 (underlay 172.30.10.12, overlay 10.100.0.12/24)..."
docker compose exec -T vtep2 bash /scripts/configure-vtep.sh \
  172.30.10.12 172.30.10.11 10.100.0.12/24 02:00:00:00:01:12

echo "==> Static VXLAN tunnel ready (VNI 10100, UDP dstport 4789, flood-and-learn)."
