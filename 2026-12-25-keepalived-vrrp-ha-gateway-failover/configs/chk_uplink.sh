#!/bin/sh
# configs/chk_uplink.sh — Tracked health check executed every 1s by Keepalived on GW-Primary.
# Exits 0 when both the simulated uplink health marker (/tmp/gw_healthy) and eth1 link are UP.
# On 2 consecutive failures (fall 2), Keepalived applies weight -60 (priority 150 -> 90).

if [ -f /tmp/gw_healthy ] && ip link show eth1 2>/dev/null | grep -q "UP"; then
    exit 0
fi
exit 1
