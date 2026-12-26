#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true

$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit audited DROP for untrusted WAN probes toward internal transit/app subnets
$IPT -A FORWARD -i eth2 -s 192.0.2.0/24 -d 10.91.20.0/24 -j DROP
$IPT -A FORWARD -i eth2 -s 192.0.2.0/24 -d 10.91.12.0/30 -j DROP
$IPT -A FORWARD -i eth2 -s 192.0.2.0/24 -d 10.91.10.0/24 -j DROP

# Permit authorized NetMon Trippy probe (ICMP, UDP traceroute, TCP/8080 app trace)
$IPT -A FORWARD -i eth0 -o eth1 -s 10.91.10.10/32 -d 10.91.20.20/32 -p icmp -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.91.10.10/32 -d 10.91.20.20/32 -p tcp --dport 8080 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.91.10.10/32 -d 10.91.20.20/32 -p udp --dport 33434:33600 -j ACCEPT

# Permit ICMP time-exceeded & echo replies along the routed BGP transit path
$IPT -A FORWARD -i eth1 -o eth0 -p icmp -j ACCEPT
echo "R1 iptables-nft policy applied."
