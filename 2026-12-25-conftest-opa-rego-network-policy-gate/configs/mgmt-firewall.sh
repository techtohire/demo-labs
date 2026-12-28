#!/bin/sh
# configs/mgmt-firewall.sh — 3-Zone Management Firewall Protecting Router-Config-Agent (172.16.81.10:8080)
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.81.10 -p tcp --dport 8080 -j DROP
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.81.10.10 -d 172.16.81.10 -p tcp --dport 8080 -j ACCEPT
