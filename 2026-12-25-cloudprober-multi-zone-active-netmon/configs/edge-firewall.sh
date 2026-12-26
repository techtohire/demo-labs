#!/bin/sh
# configs/edge-firewall.sh — 3-Zone Active Synthetic Network Monitoring Firewall on Edge-FRR-FW
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

IPT=$(command -v iptables-nft || command -v iptables)
$IPT -F
$IPT -X
$IPT -P INPUT ACCEPT
$IPT -P OUTPUT ACCEPT
$IPT -P FORWARD DROP

$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Permit ONLY Cloudprober-Monitor (10.89.10.10) -> App-Service-A (.10) & App-Service-B (.20) :8080
$IPT -A FORWARD -i eth0 -o eth1 -s 10.89.10.10/32 -d 172.16.89.10/32 -p tcp --dport 8080 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.89.10.10/32 -d 172.16.89.20/32 -p tcp --dport 8080 -j ACCEPT

# Explicitly drop WAN-Scanner (10.89.30.10) -> Cloudprober :9313 & App Services :8080
$IPT -A FORWARD -i eth2 -o eth0 -s 10.89.30.10/32 -d 10.89.10.10/32 -p tcp --dport 9313 -j DROP
$IPT -A FORWARD -i eth2 -o eth1 -s 10.89.30.10/32 -d 172.16.89.0/24 -p tcp --dport 8080 -j DROP
$IPT -A FORWARD -p icmp -j ACCEPT
