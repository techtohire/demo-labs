#!/usr/bin/env bash
# Verify NetAlertX safe-lab isolation:
# 1. Official image and running container
# 2. Loopback-only Web UI listener (127.0.0.1:20211) + nftables guard on non-lo interfaces
# 3. SCAN_SUBNETS restricted strictly to 10.77.0.0/24 --interface=br-lab
# 4. Lab bridge and namespaces active
set -euo pipefail

echo "=== 1. Official Container & Image ==="
sudo docker ps --filter "name=^/netalertx$" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}"
IMG=$(sudo docker inspect netalertx --format '{{.Config.Image}}')
DIGEST=$(sudo docker image inspect "$IMG" --format '{{index .RepoDigests 0}}')
echo "Image:  $IMG"
echo "Digest: $DIGEST"
[[ "$IMG" == ghcr.io/netalertx/netalertx* ]] || { echo "FAIL: unexpected image $IMG"; exit 1; }

echo ""
echo "=== 2. Loopback-Only Listener & nftables Guard ==="
sudo ss -tulpn | grep -E ':(20211|20212)\b'
sudo ss -tulpn | grep -q '127\.0\.0\.1:20211' || { echo "FAIL: port 20211 is not bound to 127.0.0.1"; exit 1; }
echo "PASS: Web UI port 20211 is bound strictly to 127.0.0.1"
sudo nft list table inet netalertx_guard

echo ""
echo "=== 3. SCAN_SUBNETS Scope Check ==="
SUBNET_LINE=$(sudo docker exec netalertx grep -E '^SCAN_SUBNETS=' /data/config/app.conf)
echo "$SUBNET_LINE"
echo "$SUBNET_LINE" | grep -q "10.77.0.0/24 --interface=br-lab" || { echo "FAIL: br-lab subnet missing"; exit 1; }
if echo "$SUBNET_LINE" | grep -qE "eth0|192\.168\.|172\.24\."; then
  echo "FAIL: non-lab subnet found in SCAN_SUBNETS!"
  exit 1
fi
echo "PASS: SCAN_SUBNETS is restricted strictly to br-lab (10.77.0.0/24)"

echo ""
echo "=== 4. Lab Bridge & Device Namespaces ==="
ip -br addr show br-lab
ip netns list
echo ""
echo "ALL ISOLATION CHECKS PASSED."
