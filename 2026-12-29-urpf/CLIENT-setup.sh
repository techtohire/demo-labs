#!/bin/sh
ip addr add 192.0.2.10/24 dev eth0
ip link set eth0 up
ip route replace default via 192.0.2.1
