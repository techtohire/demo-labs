#!/bin/sh
set -eu

find_iface() {
    prefix="$1"
    ip -4 -o addr show | awk -v p="$prefix" '$4 ~ ("^" p) { print $2; exit }'
}

LAN_IF="$(find_iface '10\.0\.0\.')"
ALT_IF="$(find_iface '10\.0\.2\.')"
AREA1_IF="$(find_iface '10\.0\.1\.')"

sed \
    -e "s|@LAN_IF@|${LAN_IF:-eth0}|g" \
    -e "s|@ALT_IF@|${ALT_IF:-eth1}|g" \
    -e "s|@AREA1_IF@|${AREA1_IF:-eth2}|g" \
    /etc/frr/frr.conf.tmpl > /etc/frr/frr.conf

chown frr:frr /etc/frr/frr.conf 2>/dev/null || true
chmod 640 /etc/frr/frr.conf 2>/dev/null || true

exec /usr/lib/frr/docker-start
