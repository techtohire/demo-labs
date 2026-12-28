#!/bin/sh
# configs/edge-firewall.sh — 3-Zone SecOps Collector Firewall Protecting Syslog-NG-Hub (172.16.82.10:514)
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Explicitly DROP untrusted WAN log spoofing on TCP/514
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.82.10 -p tcp --dport 514 -j DROP
# Allow ONLY Prod-Sensor (10.82.10.10) to stream RFC5424 security events to Syslog-NG-Hub :514/tcp
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.82.10.10 -d 172.16.82.10 -p tcp --dport 514 -j ACCEPT
