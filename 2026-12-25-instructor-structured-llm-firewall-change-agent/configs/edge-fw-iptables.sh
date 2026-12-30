#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F INPUT
$IPT -A INPUT -i lo -j ACCEPT
$IPT -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Permit NetOps Agent -> Edge-FRR-FW :9000; DROP WAN access to :9000
$IPT -A INPUT -i eth0 -s 10.110.10.10 -p tcp --dport 9000 -j ACCEPT
$IPT -A INPUT -i eth2 -p tcp --dport 9000 -j DROP

$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Permit Instructor Agent -> LLM Inference API :8000
$IPT -A FORWARD -s 10.110.10.10 -d 172.16.110.20 -p tcp --dport 8000 -j ACCEPT
# Default-deny WAN -> Protected App DMZ (explicit counter rule)
$IPT -A FORWARD -s 198.51.100.0/24 -d 172.16.110.0/24 -j DROP
