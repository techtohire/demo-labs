#!/bin/sh
# Run inside the isolated source host, as root.
set -eu
hostname source
ip link set eth0 up
ip addr add "${SOURCE_CIDR:-10.10.10.2/24}" dev eth0
ip route add default via "${SOURCE_GATEWAY:-10.10.10.1}"
