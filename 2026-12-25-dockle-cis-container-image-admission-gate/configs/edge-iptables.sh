#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Allow Build-CI-Runner (eth0, 10.122.10.0/24) -> Dockle-Gate (eth1, 172.16.122.10:8080)
$IPT -A FORWARD -i eth0 -o eth1 -s 10.122.10.0/24 -d 172.16.122.10 -p tcp --dport 8080 -j ACCEPT
# Allow Dockle-Gate (eth1, 172.16.122.10) -> Prod-Image-Registry (eth2, 172.16.123.20:9090)
$IPT -A FORWARD -i eth1 -o eth2 -s 172.16.122.10 -d 172.16.123.20 -p tcp --dport 9090 -j ACCEPT
# Count & drop direct CI -> Prod bypass
$IPT -A FORWARD -i eth0 -o eth2 -s 10.122.10.0/24 -d 172.16.123.0/24 -j DROP
