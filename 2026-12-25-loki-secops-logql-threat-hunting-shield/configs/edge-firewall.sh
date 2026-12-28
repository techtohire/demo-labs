#!/bin/sh
# Edge-FRR-FW Anti-Spoof Telemetry Shield for Grafana Loki SecOps Lab (Demo #68)
# eth0: Prod-App        (10.69.10.0/24)
# eth1: Loki-SecOps-Hub (172.16.69.0/24)
# eth2: WAN-Spoofer     (10.69.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counter blocking WAN-Spoofer from poisoning Loki-SecOps-Hub (:3100)
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.69.10 -p tcp --dport 3100 -j DROP
iptables-nft -A FORWARD -i eth2 -j DROP

# Allow strictly Prod-App (10.69.10.10) -> Loki-SecOps-Hub (172.16.69.10:3100)
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.69.10.10 -d 172.16.69.10 -p tcp --dport 3100 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.69.10.10 -d 172.16.69.10 -p icmp -j ACCEPT
