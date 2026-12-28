#!/bin/sh
# Mgmt-FRR-FW Fleet SSH Policy for Nornir Intent-Driven Lab (Demo #70)
# eth0: Nornir-Controller (10.71.10.0/24)
# eth1: Core-Mgmt-LAN     (172.16.71.0/24 -> Spine-FRR-1 .11, Leaf-FRR-1 .12)
# eth2: Corp-User         (10.71.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counter blocking Corp-User from reaching ANY router in 172.16.71.0/24 on SSH :22
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.71.0/24 -p tcp --dport 22 -j DROP
iptables-nft -A FORWARD -i eth2 -j DROP

# Allow strictly Nornir-Controller (10.71.10.10) -> Spine-FRR-1 (.11) & Leaf-FRR-1 (.12) SSH :22
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.71.10.10 -d 172.16.71.11 -p tcp --dport 22 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.71.10.10 -d 172.16.71.12 -p tcp --dport 22 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.71.10.10 -d 172.16.71.0/24 -p icmp -j ACCEPT
