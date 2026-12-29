#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP

$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Allow AI-SecOps-Scanner (eth0, 10.119.10.0/24) -> LLM-Guardrail-Gateway (eth1, 172.16.119.10:8080)
$IPT -A FORWARD -i eth0 -o eth1 -s 10.119.10.0/24 -d 172.16.119.10 -p tcp --dport 8080 -j ACCEPT
# Allow LLM-Guardrail-Gateway (eth1, 172.16.119.10) -> Internal-LLM-Server (eth2, 172.16.120.20:8000)
$IPT -A FORWARD -i eth1 -o eth2 -s 172.16.119.10 -d 172.16.120.20 -p tcp --dport 8000 -j ACCEPT
# Explicitly count & drop direct Scanner -> Internal LLM bypass
$IPT -A FORWARD -i eth0 -o eth2 -s 10.119.10.0/24 -d 172.16.120.0/24 -j DROP
