#!/bin/sh
# configs/edge-firewall.sh — 4-Zone Authelia Forward-Auth Edge Firewall (Default FORWARD DROP)
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP rules blocking direct Internal-App :8080 & direct Authelia :9091 bypasses
iptables-nft -A FORWARD -i eth3 -o eth2 -d 10.79.20.10 -p tcp --dport 8080 -j DROP
iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.79.20.10 -p tcp --dport 8080 -j DROP
iptables-nft -A FORWARD -i eth3 -o eth1 -d 172.16.79.10 -p tcp --dport 9091 -j DROP
iptables-nft -A FORWARD -i eth0 -o eth1 -d 172.16.79.10 -p tcp --dport 9091 -j DROP

# Allow Corp-Client & WAN-Untrusted ONLY to NGINX Edge Gateway HTTPS :443
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.79.10.10 -d 172.16.79.10 -p tcp --dport 443 -j ACCEPT
iptables-nft -A FORWARD -i eth3 -o eth1 -s 10.79.30.10 -d 172.16.79.10 -p tcp --dport 443 -j ACCEPT

# Allow ONLY Edge Gateway (172.16.79.10) to forward authenticated requests to Internal-App :8080
iptables-nft -A FORWARD -i eth1 -o eth2 -s 172.16.79.10 -d 10.79.20.10 -p tcp --dport 8080 -j ACCEPT
