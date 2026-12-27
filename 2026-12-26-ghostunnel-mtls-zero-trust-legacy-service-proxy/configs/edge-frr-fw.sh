#!/bin/sh
# Edge-FRR-FW Zero-Trust Hairpin Firewall for Ghostunnel mTLS Proxy Lab
# eth0: 10.153.10.1/24 (Authorized-Client LAN)
# eth1: 10.153.30.1/24 (Ghostunnel-mTLS-Proxy DMZ)
# eth2: 10.153.20.1/24 (Legacy-Plaintext-API Vault Zone)
# eth3: 198.51.100.1/24 (Untrusted WAN)
set -e
sysctl -w net.ipv4.ip_forward=1 >/dev/null
iptables-nft -F
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables-nft -A FORWARD -i eth3 -j DROP
iptables-nft -A INPUT -i eth3 -p tcp -j DROP
# Mandatory mTLS hairpin: Client -> Ghostunnel :8443 -> Legacy Plaintext API :8080
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.153.10.10 -d 10.153.30.10 -p tcp --dport 8443 -j ACCEPT
iptables-nft -A FORWARD -i eth1 -o eth2 -s 10.153.30.10 -d 10.153.20.10 -p tcp --dport 8080 -j ACCEPT
# Explicitly block direct plaintext bypass Client -> Legacy API
iptables-nft -A FORWARD -i eth0 -o eth2 -j DROP
echo "Edge-FRR-FW iptables-nft Ghostunnel mTLS hairpin lockdown applied."
