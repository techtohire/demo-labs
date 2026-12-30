#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true

# INPUT lockdown: permit authorized NetMon-Scraper (10.92.10.10) to TCP/9342, drop WAN-Scanner (192.0.2.0/24)
$IPT -F INPUT
$IPT -P INPUT ACCEPT
$IPT -A INPUT -i eth2 -s 192.0.2.0/24 -p tcp --dport 9342 -j DROP
$IPT -A INPUT -i eth2 -s 192.0.2.0/24 -p tcp --dport 179 -j DROP

# FORWARD lockdown: drop WAN-Scanner lateral transit toward internal zones
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
$IPT -A FORWARD -i eth2 -s 192.0.2.0/24 -d 10.92.0.0/16 -j DROP
$IPT -A FORWARD -i eth0 -o eth1 -s 10.92.10.10/32 -d 10.92.12.0/30 -j ACCEPT
echo "R1 iptables-nft INPUT/FORWARD exporter lockdown applied."
