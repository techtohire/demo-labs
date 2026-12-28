#!/bin/sh
set -eu
case "$1" in
 server) last=20 ;;
 test) last=99 ;;
 *) exit 1 ;;
esac
ip netns exec "$1" dnsmasq --port=0 --interface=lan --bind-interfaces --no-ping --dhcp-range=10.77.0.$last,10.77.0.$last,255.255.255.0,1h --dhcp-leasefile=/tmp/$1.leases --pid-file=/tmp/$1.pid --log-dhcp --log-facility=/tmp/$1.log
cat /tmp/$1.log
