#!/usr/bin/env bash
set -euo pipefail

# Clean up any previous run
sudo ip netns del ws-demo-srv 2>/dev/null || true
sudo ip netns del ws-demo-cli 2>/dev/null || true
sudo ip link del ws-lab0 2>/dev/null || true

# Create isolated client and server namespaces connected by a veth pair (RFC 5737 TEST-NET-2)
sudo ip netns add ws-demo-cli
sudo ip netns add ws-demo-srv
sudo ip link add ws-lab0 type veth peer name ws-lab-srv
sudo ip link set ws-lab0 netns ws-demo-cli
sudo ip link set ws-lab-srv netns ws-demo-srv

# Configure addresses: client=198.51.100.20/24, server=198.51.100.10/24
sudo ip netns exec ws-demo-cli ip link set lo up
sudo ip netns exec ws-demo-cli ip addr add 198.51.100.20/24 dev ws-lab0
sudo ip netns exec ws-demo-cli ip link set ws-lab0 up

sudo ip netns exec ws-demo-srv ip link set lo up
sudo ip netns exec ws-demo-srv ip addr add 198.51.100.10/24 dev ws-lab-srv
sudo ip netns exec ws-demo-srv ip link set ws-lab-srv up

# Disable IPv6 on the lab veth pair to keep the capture focused on IPv4/ARP/ICMP/DNS/HTTP
sudo ip netns exec ws-demo-cli sysctl -qw net.ipv6.conf.ws-lab0.disable_ipv6=1
sudo ip netns exec ws-demo-srv sysctl -qw net.ipv6.conf.ws-lab-srv.disable_ipv6=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
sudo ip netns exec ws-demo-srv nohup python3 "${SCRIPT_DIR}/lab_server.py" >/tmp/ws-lab-server.log 2>&1 &
echo $! | sudo tee /tmp/ws-lab-server.pid >/dev/null
sleep 1
cat /tmp/ws-lab-server.log
