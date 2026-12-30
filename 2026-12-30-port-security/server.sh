#!/bin/sh
# Run INSIDE the dedicated Alpine SERVER, with iperf3 already installed.
set -eu
hostname SERVER
killall udhcpc 2>/dev/null || true
ip addr flush dev eth0
ip addr add 10.20.20.2/24 dev eth0
ip link set eth0 up
ip route replace default via 10.20.20.1
iperf3 -s -D
