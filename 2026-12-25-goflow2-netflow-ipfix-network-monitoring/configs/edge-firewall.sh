#!/bin/sh
# configs/edge-firewall.sh — 3-Zone NetFlow v9 Anti-Spoofing Monitoring Firewall on Edge-FRR-FW
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

IPT=$(command -v iptables-nft || command -v iptables)
$IPT -F
$IPT -X
$IPT -P INPUT ACCEPT
$IPT -P OUTPUT ACCEPT
$IPT -P FORWARD DROP

$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Permit ONLY NetFlow-Router-Exporter (10.88.10.10) -> GoFlow2-Collector (172.16.88.10) UDP/2055 & TCP/8080
$IPT -A FORWARD -i eth0 -o eth1 -s 10.88.10.10/32 -d 172.16.88.10/32 -p udp --dport 2055 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.88.10.10/32 -d 172.16.88.10/32 -p tcp --dport 8080 -j ACCEPT

# Explicitly drop WAN-Spoofer (10.88.30.10) -> GoFlow2-Collector :2055 & :8080
$IPT -A FORWARD -i eth2 -o eth1 -s 10.88.30.10/32 -d 172.16.88.10/32 -p udp --dport 2055 -j DROP
$IPT -A FORWARD -i eth2 -o eth1 -s 10.88.30.10/32 -d 172.16.88.10/32 -p tcp --dport 8080 -j DROP
$IPT -A FORWARD -p icmp -j ACCEPT
