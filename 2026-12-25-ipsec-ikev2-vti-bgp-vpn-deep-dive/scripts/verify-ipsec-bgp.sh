#!/usr/bin/env bash
# 4-Layer IPsec IKEv2 VTI & BGP Diagnostics Script
set -euo pipefail

PEER_VTI_IP="${PEER_VTI_IP:-169.254.10.2}"
DST_PREFIX="${DST_PREFIX:-10.20.0.0/16}"
WAN_IF="${WAN_IF:-eth0}"

echo "=== [1/4] IKEv2 & Child SA Status ==="
swanctl --list-sas || true

echo "=== [2/4] Kernel XFRM State & Non-Zero Error Counters ==="
ip -s xfrm state || true
echo "--- /proc/net/xfrm_stat (non-zero) ---"
grep -v ' 0$' /proc/net/xfrm_stat || echo "Zero XFRM errors!"

echo "=== [3/4] FRR BGP Summary, BFD Peers & Kernel Route ==="
vtysh -c "show bgp ipv4 unicast summary" -c "show bfd peers brief" || true
ip route show "$DST_PREFIX" || true

echo "=== [4/4] End-to-End 1400B MTU Check (DF bit enforced) ==="
ping -M do -s 1372 -c 4 "$PEER_VTI_IP" || true
echo "Tip for live capture: sudo tcpdump -ni ${WAN_IF} 'udp port 500 or udp port 4500 or esp'"
