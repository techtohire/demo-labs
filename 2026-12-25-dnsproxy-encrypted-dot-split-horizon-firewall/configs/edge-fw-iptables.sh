#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Drop direct plaintext DNS bypass from Corp-Client to WAN
$IPT -A FORWARD -s 10.107.10.0/24 -d 198.51.100.0/24 -j DROP
# Drop any plaintext UDP/TCP 53 from DNSProxy-Edge to WAN (force encrypted DoT :853 only)
$IPT -A FORWARD -s 172.16.107.10 -d 198.51.100.0/24 -p udp --dport 53 -j DROP
$IPT -A FORWARD -s 172.16.107.10 -d 198.51.100.0/24 -p tcp --dport 53 -j DROP
# Permit Corp-Client -> DNSProxy-Edge DNS :53
$IPT -A FORWARD -s 10.107.10.0/24 -d 172.16.107.10 -p udp --dport 53 -j ACCEPT
$IPT -A FORWARD -s 10.107.10.0/24 -d 172.16.107.10 -p tcp --dport 53 -j ACCEPT
# Permit ONLY encrypted DNS-over-TLS (TCP :853) from DNSProxy-Edge -> Upstream-DoT-Resolver
$IPT -A FORWARD -s 172.16.107.10 -d 198.51.100.20 -p tcp --dport 853 -j ACCEPT
