#!/bin/sh
set -eu
ip addr add 10.10.20.2/24 dev eth0
ip link set eth0 up
ip route add 10.10.10.0/24 via 10.10.20.1
# Install Python and twampy separately; remove any temporary NAT link before testing.
