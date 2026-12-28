#!/bin/sh
# Edge-FRR-FW Scoped API Audit Policy for Feroxbuster Lab (Demo #67)
# eth0: Sec-Scanner     (10.68.10.0/24)
# eth1: DMZ-API-Gateway (172.16.68.0/24)
# eth2: Internal-DB     (10.68.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counter isolating Internal-DB (10.68.30.10:5432) from Sec-Scanner
iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.68.30.10 -j DROP

# Allow authorized Sec-Scanner -> DMZ-API-Gateway HTTP (:80) ONLY
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.68.10.10 -d 172.16.68.10 -p tcp --dport 80 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.68.10.10 -d 172.16.68.10 -p icmp -j ACCEPT
