#!/bin/sh
# Edge-FRR-FW Stateful Segmentation Policy for Telegraf SecOps Pipeline (Demo #60)
# eth0: Prod-Sensor (10.61.10.0/24)
# eth1: SOC-Telegraf (172.16.61.0/24)
# eth2: WAN-Spoofer (10.61.30.0/24)

sysctl -w net.ipv4.ip_forward=1 >/dev/null

iptables-nft -F
iptables-nft -X
iptables-nft -P INPUT ACCEPT
iptables-nft -P OUTPUT ACCEPT
iptables-nft -P FORWARD DROP

# Allow established/related return traffic
iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

# Explicit DROP + counter for untrusted WAN-Spoofer targeting SOC-Telegraf ingestion & exporter ports
iptables-nft -A FORWARD -i eth2 -o eth1 -d 172.16.61.10 -p tcp -m multiport --dports 8080,6514,9273 -j DROP

# Allow authorized Prod-Sensor -> SOC-Telegraf (HTTP :8080, Syslog TCP :6514, Prometheus :9273)
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.61.10.10 -d 172.16.61.10 -p tcp -m multiport --dports 8080,6514,9273 -j ACCEPT
iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.61.10.10 -d 172.16.61.10 -p icmp -j ACCEPT
