#!/bin/sh
# Edge-FRR-FW Stateful SecOps Compliance Telemetry Policy for Lynis Lab (Demo #64)
# eth0: SOC-Compliance-Hub (10.65.10.0/24)
# eth1: DMZ-App-Host       (172.16.65.0/24)
# eth2: WAN-Attacker       (10.65.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counters blocking WAN-Attacker from forging compliance reports (:8080) or probing SSH (:22)
iptables-nft -A FORWARD -i eth2 -o eth0 -d 10.65.10.10 -p tcp --dport 8080 -j DROP
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.65.10 -p tcp --dport 22 -j DROP

# Allow authorized DMZ-App-Host -> SOC-Compliance-Hub (:8080 compliance telemetry upload ONLY)
iptables-nft -A FORWARD -i eth1 -o eth0 -s 172.16.65.10 -d 10.65.10.10 -p tcp --dport 8080 -j ACCEPT
iptables-nft -A FORWARD -i eth1 -o eth0 -s 172.16.65.10 -d 10.65.10.10 -p icmp -j ACCEPT
