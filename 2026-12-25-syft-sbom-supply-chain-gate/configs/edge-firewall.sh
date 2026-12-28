#!/bin/sh
# configs/edge-firewall.sh — 3-zone perimeter firewall protecting Release-Gate-Hub (172.16.77.10:8080)
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

# Allow established return traffic
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicitly DROP untrusted WAN probes to Release-Gate-Hub :8080 (with counters)
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.77.10 -p tcp --dport 8080 -j DROP

# Allow authorized Build-Runner (10.77.10.10) to submit Syft SBOMs to Release-Gate-Hub :8080
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.77.10.10 -d 172.16.77.10 -p tcp --dport 8080 -j ACCEPT
