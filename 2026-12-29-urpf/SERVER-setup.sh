#!/bin/sh
ip addr add 198.51.100.10/24 dev eth0
ip link set eth0 up
ip route replace default via 198.51.100.1
