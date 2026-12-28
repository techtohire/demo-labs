#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if (( EUID != 0 )); then echo "Run inside the Linux Docker host as root."; exit 1; fi
for name in leaf edge; do
  if docker container inspect "lldp-demo-$name" >/dev/null 2>&1; then echo "Device already exists"; exit 1; fi
done
if docker network inspect lldp-demo-net >/dev/null 2>&1; then echo "Network already exists"; exit 1; fi
trap 'bash cleanup.sh' EXIT
trap 'exit 130' INT TERM

printf '\n%s\n' 'Host and helpers'
docker image ls alpine:3.22
cat devices.sh
source devices.sh

printf '\n%s\n' 'Start Leaf and Edge'
docker network create --label lldp-demo.owner=direct lldp-demo-net
node leaf
node edge

printf '\n%s\n' 'Install the tools'
leaf apk add lldpd iproute2 tcpdump
edge apk add lldpd iproute2

printf '\n%s\n' 'Build the direct link'
wire
leaf ip link set swp1 address 02:00:00:00:01:01 up
edge ip link set uplink address 02:00:00:00:02:01 up
leaf ip addr add 192.0.2.1/30 dev swp1
edge ip addr add 192.0.2.2/30 dev uplink
leaf ip -br link show swp1
leaf ping -c 2 192.0.2.2

printf '\n%s\n' 'Configure discovery'
cat leaf.conf
docker cp leaf.conf lldp-demo-leaf:/etc/lldpd.conf
leaf lldpd -I swp1 -C swp1 -S Leaf -m 192.0.2.1

printf '\n%s\n' 'One speaker active'
sleep 6
leaf lldpcli show interfaces
leaf lldpcli show neighbors

printf '\n%s\n' 'Start Edge'
cat edge.conf
docker cp edge.conf lldp-demo-edge:/etc/lldpd.conf
edge lldpd -I uplink -C uplink -S Edge -m 192.0.2.2

printf '\n%s\n' 'Decode a real advertisement'
sleep 6
leaf timeout 10 tcpdump -Q in -eni swp1 -v -c 1 ether proto 0x88cc

printf '\n%s\n' 'Read the neighbor table'
leaf lldpcli show neighbors
edge lldpcli show neighbors

printf '\n%s\n' 'Measure refreshes'
leaf lldpcli show statistics
leaf timeout 12 tcpdump -ttt -Q in -ni swp1 -c 3 ether proto 0x88cc

printf '\n%s\n' 'Carrier loss'
edge ip link set uplink down
leaf ip -br link show swp1
sleep 2
leaf lldpcli show neighbors

printf '\n%s\n' 'Restore the link'
edge ip link set uplink up
sleep 6
leaf lldpcli show neighbors summary

printf '\n%s\n' 'One-way discovery'
edge lldpcli configure ports uplink lldp status rx-only
leaf ping -c 1 192.0.2.2
sleep 15
leaf lldpcli show neighbors
leaf lldpcli show statistics
edge lldpcli show neighbors
edge lldpcli show interfaces

printf '\n%s\n' 'Recover transmission'
edge lldpcli configure ports uplink lldp status rx-and-tx
sleep 6
leaf lldpcli show neighbors summary

printf '\n%s\n' 'Production rollout'
leaf lldpcli show interfaces
