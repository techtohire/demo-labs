#!/bin/sh
# Edge-FRR-FW Stateful Zero-Inbound Policy for Chisel SSH-over-HTTP Lab (Demo #61)
# eth0: Private-App-Agent (10.62.10.0/24)
# eth1: DMZ-Chisel-Edge   (172.16.62.0/24)
# eth2: WAN-Client        (10.62.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counters: WAN cannot reach Private LAN OR Chisel control plane (:8000)
iptables-nft -A FORWARD -i eth2 -o eth0 -j DROP
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.62.10 -p tcp --dport 8000 -j DROP

# Allow outbound Private-App-Agent -> DMZ-Chisel-Edge (:8000 WebSocket/SSH tunnel)
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.62.10.10 -d 172.16.62.10 -p tcp --dport 8000 -j ACCEPT

# Allow WAN-Client -> DMZ-Chisel-Edge (:18080 published reverse-tunneled app ONLY)
iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.62.30.10 -d 172.16.62.10 -p tcp --dport 18080 -j ACCEPT
