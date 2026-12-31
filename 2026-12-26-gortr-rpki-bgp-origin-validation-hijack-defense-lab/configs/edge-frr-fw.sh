#!/bin/sh
# Edge-FRR-AS65601 iptables-nft Control-Plane Isolation:
# - Isolate GoRTR-RPKI-Cache (10.163.30.10:8282 & :8080) from external peers (eth1 & eth2)
# - Allow Corp-Client (10.163.10.10) <-> Legit-Peer-AS65602 / external routed prefixes cleanly
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null
iptables-nft -F
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD ACCEPT
iptables-nft -A FORWARD -i eth2 -d 10.163.30.0/24 -j DROP
iptables-nft -A FORWARD -i eth1 -d 10.163.30.0/24 -j DROP
echo "Edge-FRR-AS65601 RPKI control-plane isolation applied."
