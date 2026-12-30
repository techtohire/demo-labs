#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
$IPT -A FORWARD -s 10.106.10.0/24 -d 198.51.100.0/24 -j DROP
$IPT -A FORWARD -s 10.106.10.0/24 -d 172.16.106.10 -p tcp --dport 8080 -j ACCEPT
$IPT -A FORWARD -s 172.16.106.10 -d 198.51.100.20 -p tcp --dport 8080 -j ACCEPT
