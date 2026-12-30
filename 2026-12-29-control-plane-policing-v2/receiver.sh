#!/bin/sh
# Run inside the isolated receiver host, as root.
set -eu
hostname receiver
ip link set eth0 up
ip addr add "${RECEIVER_CIDR:-10.20.20.2/24}" dev eth0
ip route add default via "${RECEIVER_GATEWAY:-10.20.20.1}"
