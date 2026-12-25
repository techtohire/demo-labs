#!/usr/bin/env bash
# Create Linux XFRM Virtual Tunnel Interfaces (xfrm0 & xfrm1), disable rp_filter, and clamp TCP MSS to 1350.
set -euo pipefail

WAN_IF_A="${WAN_IF_A:-eth0}"
WAN_IF_B="${WAN_IF_B:-eth1}"

echo "Creating xfrm0 (if_id 10) and xfrm1 (if_id 20)..."
ip link show xfrm0 >/dev/null 2>&1 || ip link add xfrm0 type xfrm dev "$WAN_IF_A" if_id 10
ip link show xfrm1 >/dev/null 2>&1 || ip link add xfrm1 type xfrm dev "$WAN_IF_B" if_id 20

ip addr replace 169.254.10.1/30 dev xfrm0
ip addr replace 169.254.10.5/30 dev xfrm1
ip link set xfrm0 mtu 1400 up
ip link set xfrm1 mtu 1400 up

sysctl -w net.ipv4.ip_forward=1
sysctl -w net.ipv4.conf.xfrm0.rp_filter=0
sysctl -w net.ipv4.conf.xfrm1.rp_filter=0

for iface in xfrm0 xfrm1; do
  iptables -t mangle -C FORWARD -o "$iface" -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --set-mss 1350 2>/dev/null || \
    iptables -t mangle -A FORWARD -o "$iface" -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --set-mss 1350
done

echo "XFRM interfaces and TCP MSS 1350 clamping configured."
