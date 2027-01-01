#!/bin/sh
hostname H2
ip addr add 10.10.3.10/24 dev eth0
ip link set eth0 up
ip route add default via 10.10.3.1
