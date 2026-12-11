#!/usr/bin/env bash
set -euo pipefail

echo "=== Tearing down wg-easy with docker compose down (not stop) ==="
sudo docker compose down

echo ""
echo "=== Confirming no running wg-easy container or listeners ==="
sudo docker ps -a --filter "name=^/wg-easy$"
ss -tulpn | grep -E '51820|51821' || echo "OK: No listeners on 51820 or 51821."

echo ""
echo "Next step on Windows Hyper-V host (preserves VM and VHDX):"
echo "  Stop-VM -Name wg-easy-gui-demo-vm"
