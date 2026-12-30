#!/bin/sh
# Run inside CLIENT. Argument: unknown or legitimate.
set -eu
case "${1:-}" in
 unknown) mac=02:00:00:00:00:22;;
 legitimate) mac=02:00:00:00:00:11;;
 *) echo 'Usage: sh change_client_mac.sh unknown|legitimate' >&2; exit 2;;
esac
ip link set eth0 down
ip link set eth0 address "$mac"
ip link set eth0 up
ip route replace default via 10.10.10.1
ping -c 3 -W 1 10.20.20.2
