#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Allow App-Workload (eth0, 10.132.10.0/24) -> OpenBao-Secrets-GW (eth1, 172.16.132.10:8200)
$IPT -A FORWARD -i eth0 -o eth1 -s 10.132.10.0/24 -d 172.16.132.10 -p tcp --dport 8200 -j ACCEPT
# Count & drop WAN-Attacker (eth2, 198.51.100.0/24) -> OpenBao or App LAN
$IPT -A FORWARD -i eth2 -s 198.51.100.0/24 -j DROP
