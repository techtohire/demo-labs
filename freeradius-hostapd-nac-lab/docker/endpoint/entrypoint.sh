#!/usr/bin/env bash
set -euo pipefail

ENDPOINT_MODE="${ENDPOINT_MODE:-plain}"
VXLAN_ID="${VXLAN_ID:?VXLAN_ID is required}"
AUTH_UNDERLAY_IP="${AUTH_UNDERLAY_IP:?AUTH_UNDERLAY_IP is required}"
LOCAL_UNDERLAY_IP="${LOCAL_UNDERLAY_IP:?LOCAL_UNDERLAY_IP is required}"
LAN_MAC="${LAN_MAC:?LAN_MAC is required}"

log() {
    printf '[endpoint:%s] %s %s\n' "$(hostname)" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"
}

log "Waiting for eth0 underlay IP ${LOCAL_UNDERLAY_IP}..."
for _ in $(seq 1 30); do
    if ip -4 addr show dev eth0 | grep -q "${LOCAL_UNDERLAY_IP}/"; then
        break
    fi
    sleep 0.5
done

if ! ip -4 addr show dev eth0 | grep -q "${LOCAL_UNDERLAY_IP}/"; then
    log "ERROR: eth0 did not receive ${LOCAL_UNDERLAY_IP}"
    ip -4 addr show dev eth0 || true
    exit 1
fi

log "Creating VXLAN access interface lan0 (VNI=${VXLAN_ID}, local=${LOCAL_UNDERLAY_IP}, remote=${AUTH_UNDERLAY_IP}, mac=${LAN_MAC})..."
ip link del lan0 2>/dev/null || true
ip link add lan0 type vxlan id "${VXLAN_ID}" local "${LOCAL_UNDERLAY_IP}" remote "${AUTH_UNDERLAY_IP}" dev eth0 dstport 4789 nolearning
ip link set dev lan0 address "${LAN_MAC}"
ip link set dev lan0 up

mkdir -p /var/log /var/run/wpa_supplicant

run_dhcp_loop() {
    log "Starting DHCP acquisition loop on lan0..."
    while true; do
        if ! ip -4 addr show dev lan0 | grep -q 'inet '; then
            udhcpc -i lan0 -s /usr/local/bin/udhcpc-lan0.sh -f -q -n -T 3 -t 5 >>/var/log/udhcpc.log 2>&1 || true
        fi
        sleep 3
    done
}

if [ "${ENDPOINT_MODE}" = "dot1x" ]; then
    log "ENDPOINT_MODE=dot1x: starting wpa_supplicant (-D wired -i lan0)..."
    wpa_supplicant -D wired -i lan0 -c /etc/wpa_supplicant/wpa_supplicant.conf -t -d >/var/log/wpa_supplicant.log 2>&1 &
    log "Waiting 3 seconds for initial 802.1X EAPOL negotiation before DHCP..."
    sleep 3
    run_dhcp_loop &
elif [ "${ENDPOINT_MODE}" = "plain" ]; then
    log "ENDPOINT_MODE=plain: starting DHCP immediately to trigger MAB..."
    run_dhcp_loop &
else
    log "ERROR: unsupported ENDPOINT_MODE=${ENDPOINT_MODE}"
    exit 1
fi

trap 'exit 0' TERM INT
wait
