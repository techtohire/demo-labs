#!/bin/sh
set -eu

WAN_IF="${WAN_IF:-eth0}"
DHCLIENT_CONF="${DHCLIENT_CONF:-/etc/dhcp/dhclient6.conf}"
LEASE_FILE="${LEASE_FILE:-/var/lib/dhcp/dhclient6.leases}"
PID_FILE="${PID_FILE:-/run/dhclient6.pid}"
LOG_FILE="${LOG_FILE:-/var/log/dhclient6.log}"

# Record current log line count so we can wait for the fresh DHCPv6 exchange.
start_line=0
if [ -f "${LOG_FILE}" ]; then
    start_line="$(wc -l < "${LOG_FILE}")"
fi

# Stop running dhclient without releasing leases (-r is intentionally NOT used)
# so DUID and existing IA_NA / IA_PD leases in dhclient6.leases are preserved.
if [ -f "${PID_FILE}" ]; then
    old_pid="$(cat "${PID_FILE}" 2>/dev/null || true)"
    if [ -n "${old_pid}" ] && kill -0 "${old_pid}" 2>/dev/null; then
        kill "${old_pid}" 2>/dev/null || true
        sleep 0.5
    fi
fi

# Ensure no stray dhclient remains
for pid in $(pidof dhclient 2>/dev/null || true); do
    kill "${pid}" 2>/dev/null || true
done
rm -f "${PID_FILE}"
sleep 0.5

printf '[renew-dhcp6] Triggering DHCPv6 renew/rebind preserving %s\n' "${LEASE_FILE}" >> "${LOG_FILE}"

dhclient -6 -N -P -v -d \
    -cf "${DHCLIENT_CONF}" \
    -lf "${LEASE_FILE}" \
    -pf "${PID_FILE}" \
    -sf /usr/local/sbin/dhclient6-script.sh \
    "${WAN_IF}" >> "${LOG_FILE}" 2>&1 &
printf '%s\n' "$!" > "${PID_FILE}"

# Wait up to 20s for a new BOUND6/RENEW6/REBIND6 IA_PD event in the log.
i=0
while [ "$i" -lt 40 ]; do
    if tail -n "+$((start_line + 1))" "${LOG_FILE}" | grep -qE 'configured IA_PD|RENEW6|REBIND6|BOUND6'; then
        if tail -n "+$((start_line + 1))" "${LOG_FILE}" | grep -q 'configured IA_NA' \
           && tail -n "+$((start_line + 1))" "${LOG_FILE}" | grep -q 'configured IA_PD'; then
            exit 0
        fi
    fi
    i=$((i + 1))
    sleep 0.5
done

echo "Timed out waiting for DHCPv6 renew/rebind completion" >&2
tail -n "+$((start_line + 1))" "${LOG_FILE}" >&2 || true
exit 1
