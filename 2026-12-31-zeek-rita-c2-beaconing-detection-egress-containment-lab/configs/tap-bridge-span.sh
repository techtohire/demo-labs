#!/usr/bin/env bash
# configs/tap-bridge-span.sh - Linux L2 Bridge + tc mirred Passive SPAN Port
set -euo pipefail
ip link add br0 type bridge
for iface in eth0 eth1 eth2 eth3; do
  ip link set "$iface" up
  ip link set "$iface" master br0
done
ip link set br0 up
ip link set eth4 up promisc on
# Mirror 100% of ingress + egress LAN<->GW frames passively to Zeek sensor on eth4
tc qdisc add dev eth3 clsact
tc filter add dev eth3 ingress matchall action mirred egress mirror dev eth4
tc filter add dev eth3 egress matchall action mirred egress mirror dev eth4
