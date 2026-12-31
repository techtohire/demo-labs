#!/bin/sh
set -eu
sysctl -w net.ipv4.ip_forward=1 >/dev/null
iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Explicit WAN DROP counter (eth2 = 198.51.100.0/24)
iptables-nft -A FORWARD -i eth2 -j DROP
# Permit ONLY Plow-Monitor (.10.10) across eBGP transit (eth1) to API-Origin (.20.10:8080)
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.142.10.10 -d 10.142.20.10 -p tcp --dport 8080 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.142.10.10 -d 10.142.20.10 -p icmp -j ACCEPT
echo "Edge-FRR-AS65421 iptables-nft perimeter policy applied."
