#!/bin/sh
# configs/edge-firewall.sh — 3-Zone SecOps OpenTelemetry OTLP Ingestion Firewall
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

IPT=$(command -v iptables-nft || command -v iptables)
$IPT -F
$IPT -X
$IPT -P INPUT ACCEPT
$IPT -P OUTPUT ACCEPT
$IPT -P FORWARD DROP

$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Permit ONLY Prod-App-Sensor (10.86.10.10) -> OTel-Collector-Hub (172.16.86.10) OTLP/HTTP :4318 & Prom :8889
$IPT -A FORWARD -i eth0 -o eth1 -s 10.86.10.10/32 -d 172.16.86.10/32 -p tcp --dport 4318 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.86.10.10/32 -d 172.16.86.10/32 -p tcp --dport 8889 -j ACCEPT

# Explicitly drop WAN-Spoofer (10.86.30.10) -> OTel-Collector-Hub :4318 & :8889
$IPT -A FORWARD -i eth2 -o eth1 -s 10.86.30.10/32 -d 172.16.86.10/32 -p tcp --dport 4318 -j DROP
$IPT -A FORWARD -i eth2 -o eth1 -s 10.86.30.10/32 -d 172.16.86.10/32 -p tcp --dport 8889 -j DROP
$IPT -A FORWARD -p icmp -j ACCEPT
