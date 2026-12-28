#!/bin/sh
set -eu
case "$1" in
  deconfig) ip -4 addr flush dev "$interface" ;;
  bound|renew)
    ip addr replace "$ip/$mask" dev "$interface"
    ip route replace default via "$router"
    printf 'address=%s\nserver=%s\nseconds=%s\n' "$ip" "$serverid" "$lease" > /run/binding
    ;;
esac
