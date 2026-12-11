#!/usr/bin/env bash
set -euo pipefail

# Copy mounted read-only FRR config template to writable /etc/frr/frr.conf
# and append OSPF point-to-point fast-convergence timers on the dynamically
# detected transit interface (10.200.12.0/24).
if [ -f /etc/frr/frr.conf.tmpl ]; then
    cp /etc/frr/frr.conf.tmpl /etc/frr/frr.conf
fi

find_iface_by_ip() {
    local target_ip="$1"
    ip -o -4 addr show | awk -v ip="$target_ip" '$4 ~ ("^" ip "/") {print $2; exit}'
}

TRANSIT_IF=""
if [ -n "${TRANSIT_IP:-}" ]; then
    for _ in $(seq 1 20); do
        TRANSIT_IF="$(find_iface_by_ip "$TRANSIT_IP" || true)"
        if [ -n "$TRANSIT_IF" ]; then
            break
        fi
        sleep 0.5
    done
fi

if [ -n "$TRANSIT_IF" ] && [ -f /etc/frr/frr.conf ]; then
    cat >> /etc/frr/frr.conf <<EOF
!
interface ${TRANSIT_IF}
 ip ospf network point-to-point
 ip ospf hello-interval 2
 ip ospf dead-interval 6
exit
!
end
EOF
elif [ -f /etc/frr/frr.conf ]; then
    echo "end" >> /etc/frr/frr.conf
fi

if [ -f /etc/frr/frr.conf ]; then
    chown frr:frr /etc/frr/frr.conf
    chmod 0640 /etc/frr/frr.conf
fi

# Start softflowd IPFIX exporter if configured on this router (r1)
if [ -f /etc/softflowd/softflowd.conf ]; then
    # shellcheck disable=SC1091
    source /etc/softflowd/softflowd.conf

    MONITOR_IF=""
    for _ in $(seq 1 20); do
        MONITOR_IF="$(find_iface_by_ip "${MONITOR_IP}" || true)"
        if [ -n "$MONITOR_IF" ]; then
            break
        fi
        sleep 0.5
    done

    if [ -z "$MONITOR_IF" ]; then
        echo "ERROR: could not detect interface carrying ${MONITOR_IP}" >&2
        exit 1
    fi

    # Wait briefly for collector HTTP health port if on mgmt_net (avoid lost initial IPFIX template)
    COLLECTOR_HOST="${COLLECTOR%:*}"
    for _ in $(seq 1 20); do
        if nc -z -w 1 "$COLLECTOR_HOST" 8080 >/dev/null 2>&1; then
            break
        fi
        sleep 0.5
    done

    rm -f "${CONTROL_SOCKET}" "${PID_FILE}"
    echo "Starting softflowd on interface ${MONITOR_IF} (${MONITOR_IP}) -> ${COLLECTOR} (IPFIX v${EXPORT_VERSION}, 1-in-${SAMPLING_RATE})"
    # shellcheck disable=SC2086
    softflowd \
        -i "${MONITOR_IF}" \
        -n "${COLLECTOR}" \
        -v "${EXPORT_VERSION}" \
        -s "${SAMPLING_RATE}" \
        -P "${EXPORT_PROTO:-udp}" \
        -c "${CONTROL_SOCKET}" \
        -p "${PID_FILE}" \
        ${TIMEOUT_FLAGS}
fi

exec /usr/lib/frr/docker-start
