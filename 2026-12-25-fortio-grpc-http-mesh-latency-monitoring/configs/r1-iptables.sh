#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Drop unauthorized WAN probes to Fortio HTTP/gRPC backend
$IPT -A FORWARD -s 198.51.100.0/24 -d 172.16.112.0/24 -j DROP
# Permit NetOps-Fortio-Prober -> Prod-Fortio-Echo (:8080 HTTP & :8079 gRPC)
$IPT -A FORWARD -s 10.112.10.0/24 -d 172.16.112.20 -p tcp --dport 8080 -j ACCEPT
$IPT -A FORWARD -s 10.112.10.0/24 -d 172.16.112.20 -p tcp --dport 8079 -j ACCEPT
