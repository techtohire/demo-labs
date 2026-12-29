#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true

$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit audited DROP blocking AI-Code-Agent direct bypass to Prod-Automation-Runner
$IPT -A FORWARD -i eth0 -o eth2 -s 10.96.10.0/24 -d 198.51.100.0/24 -p tcp --dport 8080 -j DROP
$IPT -A FORWARD -i eth0 -o eth2 -s 10.96.10.0/24 -d 198.51.100.0/24 -j DROP

# Forced SAST inspection path: AI-Code-Agent -> Bandit-SAST-Gate (:8080) -> Prod-Automation-Runner (:8080)
$IPT -A FORWARD -i eth0 -o eth1 -s 10.96.10.10/32 -d 172.16.96.10/32 -p tcp --dport 8080 -j ACCEPT
$IPT -A FORWARD -i eth1 -o eth2 -s 172.16.96.10/32 -d 198.51.100.20/32 -p tcp --dport 8080 -j ACCEPT
echo "Edge-FRR-FW forced Bandit SAST admission firewall applied."
