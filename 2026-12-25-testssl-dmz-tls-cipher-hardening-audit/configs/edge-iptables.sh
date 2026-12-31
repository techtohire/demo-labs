#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null
$IPT -F FORWARD
$IPT -P FORWARD DROP
$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Allow SecOps-TLS-Auditor (eth0, 10.129.10.0/24) -> DMZ-Web-Gateway (eth1, 172.16.129.20:8443 & admin :9443)
$IPT -A FORWARD -i eth0 -o eth1 -s 10.129.10.0/24 -d 172.16.129.20 -p tcp -m multiport --dports 8443,9443 -j ACCEPT
# Allow WAN-Client (eth2, 198.51.100.0/24) -> DMZ-Web-Gateway HTTPS :8443 ONLY
$IPT -A FORWARD -i eth2 -o eth1 -s 198.51.100.0/24 -d 172.16.129.20 -p tcp --dport 8443 -j ACCEPT
# Count & drop WAN-Client -> DMZ admin :9443 or SecOps LAN
$IPT -A FORWARD -i eth2 -s 198.51.100.0/24 -j DROP
