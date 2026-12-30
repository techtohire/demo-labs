#!/bin/sh
hostname outside-host
ip link set eth0 up
udhcpc -i eth0 -n -q
ip route replace 10.10.10.0/24 via 192.168.122.155
ip route replace 10.20.20.0/24 via 192.168.122.155
