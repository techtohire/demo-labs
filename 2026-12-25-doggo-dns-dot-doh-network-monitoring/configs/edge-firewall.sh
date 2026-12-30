#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true

$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit audited DROP blocking WAN-Spoofer from probing internal DNS / DoH server
$IPT -A FORWARD -i eth2 -s 192.0.2.0/24 -d 172.16.97.0/24 -p udp --dport 53 -j DROP
$IPT -A FORWARD -i eth2 -s 192.0.2.0/24 -d 172.16.97.0/24 -p tcp --dport 53 -j DROP
$IPT -A FORWARD -i eth2 -s 192.0.2.0/24 -d 172.16.97.0/24 -p tcp --dport 8443 -j DROP

# Permit authorized NetMon-Doggo-Probe over UDP/53, TCP/53 & RFC 8484 DoH TCP/8443
$IPT -A FORWARD -i eth0 -o eth1 -s 10.97.10.10/32 -d 172.16.97.10/32 -p udp --dport 53 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.97.10.10/32 -d 172.16.97.10/32 -p tcp --dport 53 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.97.10.10/32 -d 172.16.97.10/32 -p tcp --dport 8443 -j ACCEPT
echo "Edge-FRR-FW multi-protocol DNS/DoH segmentation policy applied."
