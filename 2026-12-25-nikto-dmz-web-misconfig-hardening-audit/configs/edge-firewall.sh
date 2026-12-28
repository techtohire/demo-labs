#!/bin/sh
# Edge-FRR-FW Scoped Perimeter Audit Policy for Nikto Lab (Demo #63)
# eth0: Sec-Scanner    (10.64.10.0/24)
# eth1: DMZ-Web-Target (172.16.64.0/24)
# eth2: Internal-Vault (10.64.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counter keeping Sec-Scanner out of Internal-Vault (10.64.30.0/24)
iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.64.30.10 -j DROP

# Allow authorized Sec-Scanner -> DMZ-Web-Target HTTP (:80) ONLY
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.64.10.10 -d 172.16.64.10 -p tcp --dport 80 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.64.10.10 -d 172.16.64.10 -p icmp -j ACCEPT
