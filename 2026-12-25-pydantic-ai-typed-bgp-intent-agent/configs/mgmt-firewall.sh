#!/bin/sh
# configs/mgmt-firewall.sh — 3-Zone AI Network Automation Guardrail Firewall on Mgmt-FRR-FW
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

IPT=$(command -v iptables-nft || command -v iptables)
$IPT -F
$IPT -X
$IPT -P INPUT ACCEPT
$IPT -P OUTPUT ACCEPT
$IPT -P FORWARD DROP

$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Permit ONLY AI-Agent-Controller (10.90.10.10) -> Core-FRR-Router (172.16.90.10) TCP/8080
$IPT -A FORWARD -i eth0 -o eth1 -s 10.90.10.10/32 -d 172.16.90.10/32 -p tcp --dport 8080 -j ACCEPT

# Explicitly drop Corp-Untrusted (10.90.30.10) -> Core-FRR-Router :8080
$IPT -A FORWARD -i eth2 -o eth1 -s 10.90.30.10/32 -d 172.16.90.10/32 -p tcp --dport 8080 -j DROP
$IPT -A FORWARD -p icmp -j ACCEPT
