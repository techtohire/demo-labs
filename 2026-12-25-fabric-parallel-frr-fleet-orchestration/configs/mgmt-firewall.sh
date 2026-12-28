#!/bin/sh
# Mgmt-FRR-FW Stateful Fleet Management Policy for Fabric Parallel Orchestration (Demo #66)
# eth0: NetAuto-Fabric (10.67.10.0/24)
# eth1: Core Router Fleet via Core-Switch (172.16.67.0/24 -> R1 .11, R2 .12)
# eth2: Corp-User (10.67.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counter blocking Corp-User from BOTH Core FRR Routers (:22)
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.67.0/24 -p tcp --dport 22 -j DROP

# Allow ONLY NetAuto-Fabric -> Core Router Fleet (172.16.67.11 & .12) on TCP/22
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.67.10.10 -d 172.16.67.11 -p tcp --dport 22 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.67.10.10 -d 172.16.67.12 -p tcp --dport 22 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.67.10.10 -d 172.16.67.0/24 -p icmp -j ACCEPT
