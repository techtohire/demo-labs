#!/bin/sh
hostname H1
ip addr add 10.10.1.10/24 dev eth0
ip link set eth0 up
ip route add default via 10.10.1.1
