#!/bin/sh
set -eu

WAN_IF="${WAN_IF:-eth0}"
LAN_IF="${LAN_IF:-lan0}"
ONLINK_SUBNET="${ONLINK_SUBNET:-2001:db8:1:1::/64}"
DHCLIENT_CONF="${DHCLIENT_CONF:-/etc/dhcp/dhclient6.conf}"
LEASE_FILE="${LEASE_FILE:-/var/lib/dhcp/dhclient6.leases}"
PID_FILE="${PID_FILE:-/run/dhclient6.pid}"
LOG_FILE="${LOG_FILE:-/var/log/dhclient6.log}"

log() {
    printf '[entrypoint] %s\n' "$*"
}

mkdir -p "$(dirname "${LEASE_FILE}")" "$(dirname "${PID_FILE}")" "$(dirname "${LOG_FILE}")"
: > "${LOG_FILE}"

# 1. Flush Docker's auto-assigned global IPv6 address on eth0 so the client
#    gets its global address exclusively via DHCPv6 IA_NA.
log "Flushing Docker auto-assigned global IPv6 addresses on ${WAN_IF}"
ip -6 addr flush dev "${WAN_IF}" scope global || true

# 2. Ensure link-local fe80:: address on eth0 is ready (non-tentative).
i=0
while [ "$i" -lt 30 ]; do
    if ip -6 addr show dev "${WAN_IF}" scope link | grep -q 'inet6 fe80::' \
       && ! ip -6 addr show dev "${WAN_IF}" scope link | grep -q 'tentative'; then
        break
    fi
    i=$((i + 1))
    sleep 0.5
done

# 3. Preserve on-link route to the DHCPv6 access subnet on eth0.
ip -6 route replace "${ONLINK_SUBNET}" dev "${WAN_IF}"

# 4. Create and bring up the downstream dummy LAN interface (lan0).
if ! ip link show "${LAN_IF}" >/dev/null 2>&1; then
    ip link add "${LAN_IF}" type dummy
fi
ip link set "${LAN_IF}" up
sysctl -w "net.ipv6.conf.${LAN_IF}.disable_ipv6=0" >/dev/null 2>&1 || true

# 5. Start dhclient in DHCPv6 IA_NA (-N) + IA_PD (-P) mode.
log "Starting dhclient -6 -N -P on ${WAN_IF} with ${DHCLIENT_CONF}"
dhclient -6 -N -P -v -d \
    -cf "${DHCLIENT_CONF}" \
    -lf "${LEASE_FILE}" \
    -pf "${PID_FILE}" \
    -sf /usr/local/sbin/dhclient6-script.sh \
    "${WAN_IF}" >> "${LOG_FILE}" 2>&1 &
DHCLIENT_PID=$!
printf '%s\n' "${DHCLIENT_PID}" > "${PID_FILE}"

tail -n +1 -F "${LOG_FILE}" &
TAIL_PID=$!

cleanup() {
    log "Shutting down DHCPv6 client"
    if [ -f "${PID_FILE}" ]; then
        kill "$(cat "${PID_FILE}")" 2>/dev/null || true
    fi
    kill "${TAIL_PID}" 2>/dev/null || true
    exit 0
}

trap cleanup INT TERM

while true; do
    sleep 1 &
    wait $! || true
done
