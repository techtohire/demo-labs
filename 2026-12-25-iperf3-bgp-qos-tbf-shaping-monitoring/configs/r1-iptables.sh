#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Drop unauthorized WAN bandwidth floods to Prod-Iperf-Server
$IPT -A FORWARD -s 198.51.100.0/24 -d 172.16.115.0/24 -j DROP
# Permit NetOps-Iperf-Client -> Prod-Iperf-Server (:5201 TCP & UDP)
$IPT -A FORWARD -s 10.115.10.0/24 -d 172.16.115.20 -p tcp --dport 5201 -j ACCEPT
$IPT -A FORWARD -s 10.115.10.0/24 -d 172.16.115.20 -p udp --dport 5201 -j ACCEPT
