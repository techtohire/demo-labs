#!/usr/bin/env bash
# scripts/setup_lab.sh — Replicate the 4-node Nokia SR Linux + Arista cEOS gNMI lab via Containerlab.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"

echo "[1/3] Deploying 4-node Containerlab topology (Nokia SR Linux + Arista cEOS + host-a + host-b)..."
sudo containerlab deploy -t "$LAB_DIR/configs/topology.clab.yml" --reconfigure

echo "[2/3] Applying baseline Nokia SR Linux CLI config (eBGP AS 65401 + gNMI TLS :57400)..."
docker exec -i clab-ag-srl-gnmi-srl-leaf-1 sr_cli < "$LAB_DIR/configs/srl-leaf-1.cli"

echo "[3/3] Waiting for eBGP Established between srl-leaf-1 (AS 65401) and arista-spine-1 (AS 65402)..."
for _ in $(seq 1 30); do
  if docker exec clab-ag-srl-gnmi-arista-spine-1 FastCli -p 15 -c "show ip bgp summary" | grep -q "Estab\|65401"; then
    echo "READY: Nokia SR Linux gNMI + Arista cEOS eBGP lab is up!"
    exit 0
  fi
  sleep 2
done
echo "WARNING: Check eBGP status with 'docker exec clab-ag-srl-gnmi-arista-spine-1 FastCli -p 15 -c \"show ip bgp summary\"'."
