#!/bin/sh
case "$1" in
 deconfig) ip -4 addr flush dev "$interface" ;;
 bound|renew) ip addr replace "$ip/24" dev "$interface" ;;
esac
