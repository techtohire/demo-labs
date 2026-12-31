#!/bin/sh
# Edge-FRR-AS65581 iptables-nft policy:
# - Allow established/related
# - Allow NOC-Updo-Monitor (10.158.10.10) <-> App-Cluster-DMZ (10.158.20.10:8080) via eBGP transit
# - Allow NOC-Updo-Monitor (10.158.10.10) -> Webhook-Alert-Sink (10.158.30.10:9090)
# - Allow ICMP diagnostics between internal subnets
# - DROP all WAN-Attacker ingress on eth3 (198.51.100.0/24)
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null
iptables-nft -F
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables-nft -A FORWARD -i eth3 -j DROP
iptables-nft -A FORWARD -s 10.158.10.10/32 -d 10.158.20.10/32 -p tcp --dport 8080 -j ACCEPT
iptables-nft -A FORWARD -s 10.158.10.10/32 -d 10.158.30.10/32 -p tcp --dport 9090 -j ACCEPT
iptables-nft -A FORWARD -s 10.158.0.0/16 -d 10.158.0.0/16 -p icmp -j ACCEPT
echo "Edge-FRR-AS65581 iptables-nft policy applied."
