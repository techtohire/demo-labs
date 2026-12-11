#!/bin/bash
set -euo pipefail

GATEWAY_NAME="${GATEWAY_NAME:-gw}"
XFRM1_IP="${XFRM1_IP:?XFRM1_IP must be set (e.g. 10.255.1.1)}"
XFRM2_IP="${XFRM2_IP:?XFRM2_IP must be set (e.g. 10.255.2.1)}"

echo "[${GATEWAY_NAME}] Configuring sysctls..."
sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true
sysctl -w net.ipv4.conf.all.rp_filter=0 >/dev/null 2>&1 || true
sysctl -w net.ipv4.conf.default.rp_filter=0 >/dev/null 2>&1 || true
sysctl -w net.ipv4.conf.all.disable_policy=0 >/dev/null 2>&1 || true
sysctl -w net.ipv4.conf.default.disable_policy=0 >/dev/null 2>&1 || true

# Disable rp_filter on all existing interfaces
for iface in /proc/sys/net/ipv4/conf/*/rp_filter; do
    [ -w "$iface" ] && echo 0 > "$iface" || true
done

echo "[${GATEWAY_NAME}] Creating XFRM interfaces xfrm1 (if_id 101) and xfrm2 (if_id 102) in DOWN state..."
ip link del xfrm1 2>/dev/null || true
ip link del xfrm2 2>/dev/null || true

ip link add xfrm1 type xfrm if_id 101
ip link add xfrm2 type xfrm if_id 102

ip addr add "${XFRM1_IP}/30" dev xfrm1
ip addr add "${XFRM2_IP}/30" dev xfrm2

ip link set dev xfrm1 mtu 1400 down
ip link set dev xfrm2 mtu 1400 down

# Disable rp_filter and IPv6 on XFRM interfaces to keep standby/initial counters at zero
for dev in xfrm1 xfrm2; do
    [ -w "/proc/sys/net/ipv4/conf/${dev}/rp_filter" ] && echo 0 > "/proc/sys/net/ipv4/conf/${dev}/rp_filter" || true
    [ -w "/proc/sys/net/ipv4/conf/${dev}/disable_policy" ] && echo 0 > "/proc/sys/net/ipv4/conf/${dev}/disable_policy" || true
    [ -w "/proc/sys/net/ipv6/conf/${dev}/disable_ipv6" ] && echo 1 > "/proc/sys/net/ipv6/conf/${dev}/disable_ipv6" || true
done

# Ensure FRR config files are readable by frr user
mkdir -p /var/run/frr /var/log/frr
chown -R frr:frr /var/run/frr /var/log/frr

echo "[${GATEWAY_NAME}] Starting FRRouting..."
/usr/lib/frr/docker-start &
FRR_PID=$!

# Wait briefly for zebra/staticd to initialize
for _ in $(seq 1 20); do
    if vtysh -c "show version" >/dev/null 2>&1; then
        break
    fi
    sleep 0.25
done

echo "[${GATEWAY_NAME}] Starting strongSwan charon..."
rm -f /var/run/charon.vici /var/run/charon.pid
/usr/lib/strongswan/charon &
CHARON_PID=$!

# Wait for charon VICI socket to accept connections (up to 30s)
VICI_READY=0
for _ in $(seq 1 120); do
    if swanctl --stats >/dev/null 2>&1; then
        VICI_READY=1
        break
    fi
    sleep 0.25
done

if [ "${VICI_READY}" -ne 1 ]; then
    echo "[${GATEWAY_NAME}] ERROR: charon VICI interface did not become ready!" >&2
    exit 1
fi

# Give responder a brief head start if we are the initiator
if [ "${INITIATE_DELAY:-0}" != "0" ]; then
    sleep "${INITIATE_DELAY}"
fi

echo "[${GATEWAY_NAME}] Loading swanctl configuration..."
swanctl --load-all

echo "[${GATEWAY_NAME}] Gateway ready (FRR PID=${FRR_PID}, charon PID=${CHARON_PID})."

# Trap termination signals cleanly
cleanup() {
    echo "[${GATEWAY_NAME}] Shutting down..."
    kill -TERM "${CHARON_PID}" "${FRR_PID}" 2>/dev/null || true
    wait
}
trap cleanup SIGTERM SIGINT

# Keep foreground alive while both daemons run
wait -n "${CHARON_PID}" "${FRR_PID}"
EXIT_CODE=$?
echo "[${GATEWAY_NAME}] A core daemon exited with code ${EXIT_CODE}." >&2
cleanup
exit "${EXIT_CODE}"
