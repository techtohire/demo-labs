#!/bin/sh
# Run INSIDE the dedicated Alpine CLIENT, not on the Linux build host.
set -eu
hostname CLIENT
# Stop the image's background DHCP process before the deliberate MAC tests.
killall udhcpc 2>/dev/null || true
sysctl -w net.ipv6.conf.eth0.disable_ipv6=1
ip addr flush dev eth0
ip link set eth0 down
ip link set eth0 address 02:00:00:00:00:11
ip link set eth0 up
udhcpc -i eth0 -n -q -t 3
ping -c 3 -W 1 10.20.20.2
iperf3 -c 10.20.20.2 -u -b 100K -t 4
