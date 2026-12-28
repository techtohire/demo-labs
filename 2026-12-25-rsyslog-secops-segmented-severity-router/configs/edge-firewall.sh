#!/bin/sh
# Edge-FRR-FW Anti-Spoof Syslog Shield for Rsyslog SecOps Lab (Demo #72)
# eth0: Prod-App           (10.74.10.0/24)
# eth1: Rsyslog-SecOps-Hub (172.16.74.0/24)
# eth2: WAN-Spoofer        (10.74.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counter blocking WAN-Spoofer from injecting forged RFC 5424 syslog into TCP/514
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.74.10 -p tcp --dport 514 -j DROP
iptables-nft -A FORWARD -i eth2 -j DROP

# Allow strictly Prod-App (10.74.10.10) -> Rsyslog-SecOps-Hub (172.16.74.10:514) TCP syslog
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.74.10.10 -d 172.16.74.10 -p tcp --dport 514 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.74.10.10 -d 172.16.74.10 -p icmp -j ACCEPT
