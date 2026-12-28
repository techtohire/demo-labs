#!/bin/sh
# configs/edge-firewall.sh — 3-Zone Air-Gapped Cosign Artifact Verification Gate Firewall
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

IPT=$(command -v iptables-nft || command -v iptables)
$IPT -F
$IPT -X
$IPT -P INPUT ACCEPT
$IPT -P OUTPUT ACCEPT
$IPT -P FORWARD DROP

$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Permit ONLY Build-Signer (10.85.10.10) -> Prod-Verifier-Hub (172.16.85.10) TCP/8080
$IPT -A FORWARD -i eth0 -o eth1 -s 10.85.10.10/32 -d 172.16.85.10/32 -p tcp --dport 8080 -j ACCEPT

# Explicitly drop WAN-Untrusted (10.85.30.10) -> Prod-Verifier-Hub :8080
$IPT -A FORWARD -i eth2 -o eth1 -s 10.85.30.10/32 -d 172.16.85.10/32 -p tcp --dport 8080 -j DROP
$IPT -A FORWARD -p icmp -j ACCEPT
