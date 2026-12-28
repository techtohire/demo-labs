#!/usr/bin/env sh
# Edge-FRR SecOps Firewall Policy (iptables-nft) — blocks & counts WAN->DMZ unauthorized SSH/Admin scans
set -e
iptables-nft -F FORWARD
iptables-nft -P FORWARD ACCEPT

# 1. Permit established/related return flows
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# 2. Explicitly DROP & count WAN -> DMZ unauthorized SSH (22) & Admin (8443) port-scan probes
iptables-nft -A FORWARD -i eth0 -o eth1 -p tcp -m multiport --dports 22,8443 -m conntrack --ctstate NEW -m comment --comment "edge_portscan_drop" -j DROP
