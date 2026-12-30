#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.125.10.0/24 -d 172.16.125.10 -p tcp --dport 8080 -j ACCEPT
$IPT -A FORWARD -i eth1 -o eth2 -s 172.16.125.10 -d 172.16.126.20 -p tcp --dport 9090 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth2 -s 10.125.10.0/24 -d 172.16.126.0/24 -j DROP
