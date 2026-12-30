#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true

$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit audited DROP blocking GitOps-Client direct bypass to Prod-Cluster-API
$IPT -A FORWARD -i eth0 -o eth2 -s 10.101.10.0/24 -d 198.51.100.0/24 -p tcp --dport 8080 -j DROP
$IPT -A FORWARD -i eth0 -o eth2 -s 10.101.10.0/24 -d 198.51.100.0/24 -j DROP

# Forced Kyverno Policy-as-Code path: GitOps-Client -> Kyverno-Policy-Gate (:8080) -> Prod-Cluster-API (:8080)
$IPT -A FORWARD -i eth0 -o eth1 -s 10.101.10.10/32 -d 172.16.101.10/32 -p tcp --dport 8080 -j ACCEPT
$IPT -A FORWARD -i eth1 -o eth2 -s 172.16.101.10/32 -d 198.51.100.20/32 -p tcp --dport 8080 -j ACCEPT
echo "Edge-FRR-FW forced Kyverno Policy-as-Code firewall applied."
