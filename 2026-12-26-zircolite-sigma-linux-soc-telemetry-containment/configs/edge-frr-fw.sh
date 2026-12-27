#!/bin/sh
# Edge-FRR-FW iptables-nft Policy for Zircolite Sigma SOC Containment Lab
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null
iptables-nft -F
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD ACCEPT
iptables-nft -A INPUT -i eth3 -p tcp -j DROP
iptables-nft -A FORWARD -i eth3 -j DROP
echo "Edge-FRR-FW iptables-nft WAN lockdown applied (ready for dynamic Sigma containment)."
