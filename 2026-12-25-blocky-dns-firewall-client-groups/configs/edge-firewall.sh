#!/bin/sh
# configs/edge-firewall.sh — 4-Zone Forced DNS Firewall Policy on Edge-FRR-FW
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

IPT=$(command -v iptables-nft || command -v iptables)
$IPT -F
$IPT -X
$IPT -P INPUT ACCEPT
$IPT -P OUTPUT ACCEPT
$IPT -P FORWARD DROP

# Stateful return traffic
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Permit Corp-Client (10.83.10.10) -> Blocky-DNS-FW (172.16.83.10) DNS :53 and Metrics/API :4000
$IPT -A FORWARD -i eth0 -o eth1 -s 10.83.10.10/32 -d 172.16.83.10/32 -p udp --dport 53 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.83.10.10/32 -d 172.16.83.10/32 -p tcp --dport 53 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.83.10.10/32 -d 172.16.83.10/32 -p tcp --dport 4000 -j ACCEPT

# Permit Guest-Untrusted (10.83.30.10) -> Blocky-DNS-FW (172.16.83.10) DNS :53 ONLY
$IPT -A FORWARD -i eth3 -o eth1 -s 10.83.30.10/32 -d 172.16.83.10/32 -p udp --dport 53 -j ACCEPT
$IPT -A FORWARD -i eth3 -o eth1 -s 10.83.30.10/32 -d 172.16.83.10/32 -p tcp --dport 53 -j ACCEPT

# Permit ONLY Blocky-DNS-FW (172.16.83.10) -> Upstream-DNS (10.83.20.10) DNS :53
$IPT -A FORWARD -i eth1 -o eth2 -s 172.16.83.10/32 -d 10.83.20.10/32 -p udp --dport 53 -j ACCEPT
$IPT -A FORWARD -i eth1 -o eth2 -s 172.16.83.10/32 -d 10.83.20.10/32 -p tcp --dport 53 -j ACCEPT

# Explicit audited drops for direct DNS bypass & Guest management API probes
$IPT -A FORWARD -i eth0 -o eth2 -s 10.83.10.10/32 -d 10.83.20.10/32 -j DROP
$IPT -A FORWARD -i eth3 -o eth2 -s 10.83.30.10/32 -d 10.83.20.10/32 -j DROP
$IPT -A FORWARD -i eth3 -o eth1 -s 10.83.30.10/32 -d 172.16.83.10/32 -p tcp --dport 4000 -j DROP

# ICMP diagnostics to gateway IPs
$IPT -A FORWARD -p icmp -j ACCEPT
