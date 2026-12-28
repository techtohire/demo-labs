#!/bin/sh
# Edge-FRR-FW Mesh Control-Plane Shield for Headscale v0.29.9 Lab (Demo #73)
# eth0: Corp-Admin              (10.75.10.0/24)
# eth1: Headscale-Control-Plane (172.16.75.0/24)
# eth2: WAN-Untrusted           (10.75.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counters blocking WAN-Untrusted from internal metrics (:9090) & gRPC (:50443)
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.75.10 -p tcp --dport 9090 -j DROP
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.75.10 -p tcp --dport 50443 -j DROP
# Allow WAN-Untrusted to hit public :8080 ONLY (proving REST API still rejects 401 Unauthorized!)
iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.75.30.10 -d 172.16.75.10 -p tcp --dport 8080 -j ACCEPT

# Allow Corp-Admin (10.75.10.10) -> Headscale Control Plane (:8080) & Metrics (:9090)
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.75.10.10 -d 172.16.75.10 -p tcp --dport 8080 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.75.10.10 -d 172.16.75.10 -p tcp --dport 9090 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.75.10.10 -d 172.16.75.10 -p icmp -j ACCEPT
