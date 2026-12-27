#!/bin/sh
# Edge-FRR-FW Zero-Trust Hairpin Firewall for NVIDIA SkillSpector Inspection Gate
# eth0: 10.149.10.1/24 (AI-Agent-Workstation LAN)
# eth1: 10.149.30.1/24 (SkillSpector-Gate Inspection DMZ)
# eth2: 10.149.20.1/24 (Skill-Registry-Origin Upstream Zone)
# eth3: 198.51.100.1/24 (Untrusted WAN)
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

# Stateful return traffic
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Drop all WAN ingress cold
iptables-nft -A FORWARD -i eth3 -j DROP
iptables-nft -A INPUT -i eth3 -p tcp -j DROP

# Mandatory hairpin: ONLY allow Agent LAN -> SkillSpector-Gate :9000
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.149.10.10 -d 10.149.30.10 -p tcp --dport 9000 -j ACCEPT

# ONLY allow SkillSpector-Gate -> Upstream Skill Registry :8080
iptables-nft -A FORWARD -i eth1 -o eth2 -s 10.149.30.10 -d 10.149.20.10 -p tcp --dport 8080 -j ACCEPT

# Explicitly block direct Agent LAN -> Skill Registry bypass (logged via counter)
iptables-nft -A FORWARD -i eth0 -o eth2 -j DROP

echo "Edge-FRR-FW iptables-nft SkillSpector hairpin lockdown applied."
