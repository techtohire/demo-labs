#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Drop unauthorized WAN HTTP floods to Prod-API
$IPT -A FORWARD -s 198.51.100.0/24 -d 172.16.108.0/24 -j DROP
# Permit SLA-Probe -> Prod-API :8080 across eBGP transit
$IPT -A FORWARD -s 10.108.10.0/24 -d 172.16.108.20 -p tcp --dport 8080 -j ACCEPT
