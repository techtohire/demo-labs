#!/bin/sh
# configs/mgmt-firewall.sh — 4-Zone SecOps Telemetry Firewall (Default FORWARD DROP)
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

# Stateful return traffic
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP rules with counters for untrusted WAN & direct SNMP bypass attempts
iptables-nft -A FORWARD -i eth3 -o eth1 -d 172.16.78.10 -p tcp --dport 9116 -j DROP
iptables-nft -A FORWARD -i eth3 -o eth2 -d 10.78.20.10 -p udp --dport 161 -j DROP
iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.78.10.10 -d 10.78.20.10 -p udp --dport 161 -j DROP

# Scoped ALLOW: SecOps-Scraper -> SNMP-Exporter-Hub :9116/tcp
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.78.10.10 -d 172.16.78.10 -p tcp --dport 9116 -j ACCEPT

# Scoped ALLOW: SNMP-Exporter-Hub -> Core-FRR-Router :161/udp
iptables-nft -A FORWARD -i eth1 -o eth2 -s 172.16.78.10 -d 10.78.20.10 -p udp --dport 161 -j ACCEPT
