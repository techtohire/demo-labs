#!/usr/bin/env sh
# Edge-FRR stateful firewall & WAN->DMZ TCP/8080 flood-guard policy (iptables-nft backend)
set -e
iptables-nft -F FORWARD
iptables-nft -P FORWARD ACCEPT

# 1. Permit established/related return traffic
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# 2. Permit legitimate WAN -> DMZ HTTP/8080 connections up to 10/sec (burst 10)
iptables-nft -A FORWARD -i eth0 -o eth1 -p tcp --dport 8080 -m conntrack --ctstate NEW -m limit --limit 10/sec --limit-burst 10 -j ACCEPT

# 3. Drop excess WAN -> DMZ TCP/8080 flood bursts and count every dropped packet for VictoriaMetrics SecOps
iptables-nft -A FORWARD -i eth0 -o eth1 -p tcp --dport 8080 -m conntrack --ctstate NEW -m comment --comment "wan_dmz_flood_drop" -j DROP
