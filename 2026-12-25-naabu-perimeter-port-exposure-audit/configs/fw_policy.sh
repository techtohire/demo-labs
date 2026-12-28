#!/bin/sh
# Edge-FRR-FW Perimeter Policy Profiles (iptables-nft)
# Usage: sh /usr/local/bin/fw_policy.sh [permissive|hardened]
MODE="${1:-permissive}"

iptables-nft -F FORWARD
iptables-nft -Z FORWARD

if [ "$MODE" = "permissive" ]; then
  iptables-nft -P FORWARD ACCEPT
  echo "APPLIED: permissive (all WAN -> DMZ & Internal-DB ports exposed)"
else
  iptables-nft -P FORWARD DROP
  # Allow return traffic for established flows
  iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  # Least-privilege allowlist: ONLY DMZ public web ports 80 & 443 from WAN (10.31.30.0/24)
  iptables-nft -A FORWARD -s 10.31.30.0/24 -d 172.16.31.10 -p tcp --dport 80 -j ACCEPT
  iptables-nft -A FORWARD -s 10.31.30.0/24 -d 172.16.31.10 -p tcp --dport 443 -j ACCEPT
  # Explicit counted DROP rules for shadow DMZ ports & unauthorized Internal-DB lateral access
  iptables-nft -A FORWARD -s 10.31.30.0/24 -d 172.16.31.10 -p tcp -m multiport --dports 8080,6379 -j DROP
  iptables-nft -A FORWARD -s 10.31.30.0/24 -d 10.31.20.0/24 -p tcp -j DROP
  echo "APPLIED: hardened (ONLY 172.16.31.10:80,443 allowed; shadow DMZ & Internal-DB DROPPED)"
fi
