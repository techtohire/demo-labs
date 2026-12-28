#!/bin/sh
# configs/mgmt-firewall.sh — 3-Zone Out-of-Band Router Management Firewall on Mgmt-FRR-FW
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

IPT=$(command -v iptables-nft || command -v iptables)
$IPT -F
$IPT -X
$IPT -P INPUT ACCEPT
$IPT -P OUTPUT ACCEPT
$IPT -P FORWARD DROP

$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Permit ONLY Scrapli-Controller (10.84.10.10) -> Core-R1 (.11) & Core-R2 (.12) SSH TCP/22
$IPT -A FORWARD -i eth0 -o eth1 -s 10.84.10.10/32 -d 172.16.84.11/32 -p tcp --dport 22 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.84.10.10/32 -d 172.16.84.12/32 -p tcp --dport 22 -j ACCEPT

# Explicitly drop unauthorized Corp-User (10.84.30.10) -> Mgmt subnet (172.16.84.0/24)
$IPT -A FORWARD -i eth2 -o eth1 -s 10.84.30.10/32 -d 172.16.84.0/24 -j DROP
$IPT -A FORWARD -p icmp -j ACCEPT
