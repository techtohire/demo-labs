#!/bin/sh
set -eu

: "${HOST_IP:?HOST_IP must be set (e.g. 198.51.100.10/24)}"
: "${HOST_GW:?HOST_GW must be set (e.g. 198.51.100.1)}"

# Replace Docker bootstrap IPv4 address with the tenant subnet address.
ip -4 addr flush dev eth0
ip addr add "${HOST_IP}" dev eth0
ip link set dev eth0 up
ip route replace default via "${HOST_GW}" dev eth0

# Announce our MAC/IP on the segment so any existing router ARP cache updates immediately.
arping -U -c 2 -w 1 -I eth0 "${HOST_IP%/*}" >/dev/null 2>&1 || true

stop_handler() {
    if [ -n "${SLEEP_PID:-}" ]; then
        kill "${SLEEP_PID}" 2>/dev/null || true
    fi
    exit 0
}

trap stop_handler TERM INT

while true; do
    sleep 3600 &
    SLEEP_PID=$!
    wait "${SLEEP_PID}" || true
done
