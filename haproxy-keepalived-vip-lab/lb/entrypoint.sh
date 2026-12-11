#!/bin/sh
set -eu

HAPROXY_CFG="/usr/local/etc/haproxy/haproxy.cfg"
KEEPALIVED_CFG="/etc/keepalived/keepalived.conf"

# Verify front_net (10.88.10.0/24) interface matches keepalived.conf
FRONT_IFACE="$(ip -4 -o addr show | awk '$4 ~ /^10\.88\.10\./ {print $2; exit}')"
CONF_IFACE="$(awk '$1 == "interface" {print $2; exit}' "$KEEPALIVED_CFG")"

if [ -z "$FRONT_IFACE" ]; then
    echo "[entrypoint] ERROR: no interface found in 10.88.10.0/24" >&2
    exit 1
fi

if [ "$FRONT_IFACE" != "$CONF_IFACE" ]; then
    echo "[entrypoint] ERROR: 10.88.10.0/24 is on '${FRONT_IFACE}', but ${KEEPALIVED_CFG} specifies '${CONF_IFACE}'" >&2
    exit 1
fi

echo "[entrypoint] Verified front interface: ${FRONT_IFACE}"

# Validate HAProxy configuration
haproxy -c -f "$HAPROXY_CFG"

# Clean stale runtime files from any previous abrupt termination (e.g. SIGKILL)
rm -f /var/run/keepalived.pid /var/run/vrrp.pid /var/run/haproxy.sock

HAPROXY_PID=""
KEEPALIVED_PID=""

is_alive() {
    pid="$1"
    [ -r "/proc/${pid}/stat" ] || return 1
    state="$(sed 's/.*) //' "/proc/${pid}/stat" 2>/dev/null | awk '{print $1}')"
    [ -n "$state" ] && [ "$state" != "Z" ]
}

shutdown() {
    echo "[entrypoint] Received termination signal, stopping daemons..."
    if [ -n "$KEEPALIVED_PID" ]; then
        kill -TERM "$KEEPALIVED_PID" 2>/dev/null || true
    fi
    if [ -n "$HAPROXY_PID" ]; then
        kill -TERM "$HAPROXY_PID" 2>/dev/null || true
    fi
    if [ -n "$KEEPALIVED_PID" ]; then
        wait "$KEEPALIVED_PID" 2>/dev/null || true
    fi
    if [ -n "$HAPROXY_PID" ]; then
        wait "$HAPROXY_PID" 2>/dev/null || true
    fi
    exit 0
}

trap shutdown TERM INT

# Start HAProxy in foreground mode
haproxy -db -f "$HAPROXY_CFG" &
HAPROXY_PID=$!
echo "[entrypoint] Started HAProxy (PID ${HAPROXY_PID})"

# Wait briefly for HAProxy stats socket so initial Keepalived check passes cleanly
i=0
while [ ! -S /var/run/haproxy.sock ] && [ "$i" -lt 20 ]; do
    if ! is_alive "$HAPROXY_PID"; then
        echo "[entrypoint] ERROR: HAProxy exited during startup" >&2
        wait "$HAPROXY_PID" || true
        exit 1
    fi
    sleep 0.1
    i=$((i + 1))
done

# Start Keepalived in non-forking VRRP mode logging to console
keepalived --dont-fork --log-console --vrrp -f "$KEEPALIVED_CFG" &
KEEPALIVED_PID=$!
echo "[entrypoint] Started Keepalived (PID ${KEEPALIVED_PID})"

# Monitor both daemons; fail loudly if either exits
while true; do
    if ! is_alive "$HAPROXY_PID"; then
        echo "[entrypoint] ERROR: HAProxy (PID ${HAPROXY_PID}) died unexpectedly; stopping Keepalived" >&2
        wait "$HAPROXY_PID" 2>/dev/null || true
        kill -TERM "$KEEPALIVED_PID" 2>/dev/null || true
        wait "$KEEPALIVED_PID" 2>/dev/null || true
        exit 1
    fi
    if ! is_alive "$KEEPALIVED_PID"; then
        echo "[entrypoint] ERROR: Keepalived (PID ${KEEPALIVED_PID}) died unexpectedly; stopping HAProxy" >&2
        wait "$KEEPALIVED_PID" 2>/dev/null || true
        kill -TERM "$HAPROXY_PID" 2>/dev/null || true
        wait "$HAPROXY_PID" 2>/dev/null || true
        exit 1
    fi
    sleep 1 &
    wait $! || true
done
