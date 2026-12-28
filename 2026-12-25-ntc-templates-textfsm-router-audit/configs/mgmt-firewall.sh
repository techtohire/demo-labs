#!/bin/sh
# Mgmt-FRR-FW Policy for NTC-Templates Structured CLI Parser Lab (Demo #74)
# eth0: NetAuto-Parser (10.76.10.0/24)
# eth1: Core-Router    (172.16.76.0/24)
# eth2: Corp-User      (10.76.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.76.10 -p tcp --dport 22 -j DROP
iptables-nft -A FORWARD -i eth2 -j DROP
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.76.10.10 -d 172.16.76.10 -p tcp --dport 22 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.76.10.10 -d 172.16.76.10 -p icmp -j ACCEPT
