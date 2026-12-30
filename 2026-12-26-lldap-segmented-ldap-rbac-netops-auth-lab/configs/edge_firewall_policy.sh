#!/bin/sh
set -eu
ip addr flush dev eth0 || true
ip addr flush dev eth1 || true
ip addr flush dev eth2 || true
ip addr add 10.187.10.1/24 dev eth0
ip addr add 10.187.20.1/24 dev eth1
ip addr add 10.187.30.1/24 dev eth2
ip link set eth0 up
ip link set eth1 up
ip link set eth2 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null

# Enforce Zero-Trust Identity Plane isolation via iptables-nft
IPT=$(command -v iptables-nft || command -v iptables)
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Allow NetOps-Client -> Core-NetOps-Gateway API (:8080) ONLY
$IPT -A FORWARD -s 10.187.10.0/24 -d 10.187.20.10/32 -p tcp --dport 8080 -j ACCEPT

# Allow Core-NetOps-Gateway -> LLDAP-Server LDAPv3 (:3890) and GraphQL Admin (:17170)
$IPT -A FORWARD -s 10.187.20.10/32 -d 10.187.30.10/32 -p tcp --dport 3890 -j ACCEPT
$IPT -A FORWARD -s 10.187.20.10/32 -d 10.187.30.10/32 -p tcp --dport 17170 -j ACCEPT

# Explicitly DROP direct NetOps-Client -> Identity Zone (LLDAP :3890 / :17170)
$IPT -A FORWARD -s 10.187.10.0/24 -d 10.187.30.0/24 -j DROP
