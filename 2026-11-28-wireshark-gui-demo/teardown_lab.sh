#!/usr/bin/env bash
set -euo pipefail

if [ -f /tmp/ws-lab-server.pid ]; then
  sudo kill "$(cat /tmp/ws-lab-server.pid)" 2>/dev/null || true
  sudo rm -f /tmp/ws-lab-server.pid
fi
sudo ip netns del ws-demo-srv 2>/dev/null || true
sudo ip netns del ws-demo-cli 2>/dev/null || true
sudo ip link del ws-lab0 2>/dev/null || true
echo "Wireshark lab cleaned up."
