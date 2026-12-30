#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F INPUT
$IPT -A INPUT -i lo -j ACCEPT
$IPT -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Allow Prometheus scrape of bird_exporter :9324 ONLY from NetOps-Monitor
$IPT -A INPUT -i eth1 -s 172.16.105.10 -p tcp --dport 9324 -j ACCEPT
# Drop unauthorized WAN scrapes to :9324
$IPT -A INPUT -i eth2 -p tcp --dport 9324 -j DROP
