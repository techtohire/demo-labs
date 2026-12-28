#!/bin/sh
# Edge-FRR-FW Zero-Bypass Encrypted DoH Policy for DNSCrypt-Proxy Lab (Demo #65)
# eth0: Corp-Client        (10.66.10.0/24)
# eth1: DMZ-DNSCrypt-Proxy (172.16.66.0/24)
# eth2: Upstream-DoH-DNS   (10.66.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP counter blocking Corp-Client direct DNS/DoH bypass to Upstream-DoH-DNS
iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.66.30.10 -j DROP

# Allow Corp-Client -> DMZ-DNSCrypt-Proxy (:53 UDP/TCP)
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.66.10.10 -d 172.16.66.10 -p udp --dport 53 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.66.10.10 -d 172.16.66.10 -p tcp --dport 53 -j ACCEPT

# Allow DMZ-DNSCrypt-Proxy -> Upstream-DoH-DNS STRICTLY on encrypted TCP/443 (NO cleartext UDP/53!)
iptables-nft -A FORWARD -i eth1 -o eth2 -s 172.16.66.10 -d 10.66.30.10 -p tcp --dport 443 -j ACCEPT
