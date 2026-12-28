#!/bin/sh
# Mgmt-FRR-FW Stateful Management-Plane Policy for Paramiko SSHv2 Lab (Demo #62)
# eth0: NetAuto-Controller (10.63.10.0/24)
# eth1: Core-FRR-R1        (172.16.63.0/24)
# eth2: Corp-User          (10.63.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counter blocking Corp-User from router SSH management (:22)
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.63.10 -p tcp --dport 22 -j DROP

# Allow ONLY NetAuto-Controller -> Core-FRR-R1 SSHv2 / SFTP (:22)
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.63.10.10 -d 172.16.63.10 -p tcp --dport 22 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.63.10.10 -d 172.16.63.10 -p icmp -j ACCEPT
