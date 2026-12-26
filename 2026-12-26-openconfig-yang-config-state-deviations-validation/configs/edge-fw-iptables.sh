#!/bin/sh
set -eu
IPT=$(command -v iptables-nft || command -v iptables)
sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true

$IPT -F
$IPT -X
$IPT -P INPUT ACCEPT
$IPT -P OUTPUT ACCEPT
$IPT -P FORWARD DROP

$IPT -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
# Permit NetOps-YANG-Controller -> Arista-cEOS1 & Arista-cEOS2 gNMI (:6030) + ICMP
$IPT -A FORWARD -i eth0 -o eth1 -s 10.140.10.10/32 -d 10.140.20.11/32 -p tcp --dport 6030 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.140.10.10/32 -d 10.140.20.12/32 -p tcp --dport 6030 -j ACCEPT
$IPT -A FORWARD -i eth0 -o eth1 -s 10.140.10.10/32 -d 10.140.20.0/24 -p icmp -j ACCEPT
# Drop all Untrusted WAN probes to Automation LAN or cEOS Fabric
$IPT -A FORWARD -i eth2 -j DROP
$IPT -A FORWARD -j DROP
