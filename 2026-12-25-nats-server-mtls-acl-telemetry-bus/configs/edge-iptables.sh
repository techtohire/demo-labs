#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Allow Edge-Telemetry-Sensor (eth0, 10.127.10.0/24) -> NATS-Broker (eth1, 172.16.127.10:4222)
$IPT -A FORWARD -i eth0 -o eth1 -s 10.127.10.0/24 -d 172.16.127.10 -p tcp --dport 4222 -j ACCEPT
# Allow SOC-Consumer (eth2, 172.16.128.0/24) -> NATS-Broker (eth1, 172.16.127.10:4222 & :8222)
$IPT -A FORWARD -i eth2 -o eth1 -s 172.16.128.0/24 -d 172.16.127.10 -p tcp -m multiport --dports 4222,8222 -j ACCEPT
# Count & drop WAN-Attacker (eth3, 198.51.100.0/24) -> NATS-Broker or internal zones
$IPT -A FORWARD -i eth3 -s 198.51.100.0/24 -j DROP
# Count & drop direct Sensor -> SOC-Consumer lateral movement
$IPT -A FORWARD -i eth0 -o eth2 -s 10.127.10.0/24 -d 172.16.128.0/24 -j DROP
