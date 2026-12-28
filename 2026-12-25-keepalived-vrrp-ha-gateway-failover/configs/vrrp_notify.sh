#!/bin/sh
# configs/vrrp_notify.sh — Keepalived state-transition audit hook
# Arguments passed by Keepalived: $1=TYPE (INSTANCE) $2=NAME (VI_LAN) $3=STATE (MASTER|BACKUP|FAULT)

TYPE="$1"
NAME="$2"
STATE="$3"
TS="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
HOST="$(hostname)"

echo "${TS} host=${HOST} type=${TYPE} instance=${NAME} state=${STATE}" >> /var/log/vrrp-state.log
exit 0
