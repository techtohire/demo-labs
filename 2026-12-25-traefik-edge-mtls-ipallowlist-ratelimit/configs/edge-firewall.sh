#!/bin/sh
# Traefik-Edge-GW Anti-Bypass Policy (Demo #69)
# eth0: Corp-Client     (10.70.10.0/24)
# eth1: Backend-API     (172.16.70.0/24)
# eth2: Guest-Untrusted (10.70.30.0/24)
# All client traffic MUST terminate at Traefik :443 on this gateway — ZERO L3 forwarding bypass to Backend-API!

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

# Explicit DROP counters blocking direct L3 bypass from Corp-Client or Guest-Untrusted to Backend-API (:8080)
iptables-nft -A FORWARD -i eth0 -o eth1 -d 172.16.70.10 -p tcp --dport 8080 -j DROP
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.70.10 -p tcp --dport 8080 -j DROP
