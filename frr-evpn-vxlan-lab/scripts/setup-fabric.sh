#!/usr/bin/env bash
set -euo pipefail

# Idempotent overlay fabric provisioning for the FRR EVPN/VXLAN lab.
# Configures:
#   - Bridge br10010, VXLAN vxlan10010 (VNI 10010), and Anycast Gateway macvlan
#     br10010-v0 (10.10.10.1/24, MAC 00:00:5e:00:01:01) on evpn-leaf1 & evpn-leaf2.
#   - Dedicated veth pairs connecting evpn-host1 <-> evpn-leaf1 and
#     evpn-host2 <-> evpn-leaf2 (no Docker bridge shortcut on hosts).
#   - Waits for BGP L2VPN EVPN convergence and primes local ARP/neighbor learning.

VNI="10010"
BRIDGE="br10010"
VXLAN="vxlan10010"
ANYCAST_DEV="br10010-v0"
ANYCAST_IP="10.10.10.1"
ANYCAST_CIDR="10.10.10.1/24"
ANYCAST_MAC="00:00:5e:00:01:01"

LEAF1_NAME="evpn-leaf1"
LEAF1_IP="10.255.0.11"
LEAF1_BR_MAC="02:42:ac:10:00:01"

LEAF2_NAME="evpn-leaf2"
LEAF2_IP="10.255.0.12"
LEAF2_BR_MAC="02:42:ac:10:00:02"

HOST1_NAME="evpn-host1"
HOST1_IP="10.10.10.11"
HOST1_CIDR="10.10.10.11/24"
HOST1_MAC="02:42:0a:0a:0a:11"
HOST1_VETH="veth-evpn-h1"

HOST2_NAME="evpn-host2"
HOST2_IP="10.10.10.12"
HOST2_CIDR="10.10.10.12/24"
HOST2_MAC="02:42:0a:0a:0a:12"
HOST2_VETH="veth-evpn-h2"

log() {
    printf '[setup-fabric] %s\n' "$*"
}

require_cmd() {
    command -v "$1" >/dev/null 2>&1 || {
        printf '[setup-fabric] ERROR: required command not found: %s\n' "$1" >&2
        exit 1
    }
}

run_root() {
    if [ "$(id -u)" -eq 0 ]; then
        "$@"
    else
        sudo -n "$@"
    fi
}

get_container_pid() {
    local container="$1"
    local running pid
    running="$(docker inspect -f '{{.State.Running}}' "$container" 2>/dev/null || true)"
    if [ "$running" != "true" ]; then
        printf '[setup-fabric] ERROR: container %s is not running\n' "$container" >&2
        exit 1
    fi
    pid="$(docker inspect -f '{{.State.Pid}}' "$container")"
    if [ -z "$pid" ] || [ "$pid" = "0" ]; then
        printf '[setup-fabric] ERROR: invalid PID for container %s\n' "$container" >&2
        exit 1
    fi
    printf '%s' "$pid"
}

configure_leaf() {
    local leaf="$1"
    local leaf_pid="$2"
    local vtep_ip="$3"
    local br_mac="$4"

    log "Configuring overlay bridge/VXLAN/anycast gateway on ${leaf} (VTEP ${vtep_ip})..."
    docker exec "$leaf" /bin/sh -eu -c "
        if ! ip link show ${BRIDGE} >/dev/null 2>&1; then
            ip link add ${BRIDGE} type bridge stp_state 0
        fi
        ip link set ${BRIDGE} address ${br_mac}
        ip link set ${BRIDGE} type bridge ageing_time 30000

        if ! ip link show ${VXLAN} >/dev/null 2>&1; then
            ip link add ${VXLAN} type vxlan id ${VNI} dstport 4789 local ${vtep_ip} nolearning
        fi
        ip link set ${VXLAN} master ${BRIDGE}
        bridge link set dev ${VXLAN} learning off

        if ! ip link show ${ANYCAST_DEV} >/dev/null 2>&1; then
            ip link add ${ANYCAST_DEV} link ${BRIDGE} address ${ANYCAST_MAC} type macvlan mode private
        else
            ip link set ${ANYCAST_DEV} address ${ANYCAST_MAC}
        fi
    "

    # Disable IPv6 link-local addresses on overlay interfaces via host mount ns
    # so EVPN tables remain focused on the IPv4 overlay fabric.
    run_root nsenter -t "$leaf_pid" -n sysctl -w "net.ipv6.conf.${BRIDGE}.disable_ipv6=1" >/dev/null
    run_root nsenter -t "$leaf_pid" -n sysctl -w "net.ipv6.conf.${VXLAN}.disable_ipv6=1" >/dev/null
    run_root nsenter -t "$leaf_pid" -n sysctl -w "net.ipv6.conf.${ANYCAST_DEV}.disable_ipv6=1" >/dev/null

    docker exec "$leaf" /bin/sh -eu -c "
        ip link set ${BRIDGE} up
        ip link set ${VXLAN} up
        ip addr replace ${ANYCAST_CIDR} dev ${ANYCAST_DEV}
        ip link set ${ANYCAST_DEV} up
        # Pin the anycast gateway MAC locally on the bridge so unicast frames
        # to the shared gateway are delivered locally instead of flooded over VXLAN.
        bridge fdb replace ${ANYCAST_MAC} dev ${BRIDGE} self local
    "
}

attach_host_to_leaf() {
    local host="$1"
    local host_pid="$2"
    local host_cidr="$3"
    local host_mac="$4"
    local leaf="$5"
    local leaf_pid="$6"
    local leaf_veth="$7"
    local tmp_peer="${leaf_veth}p"

    log "Ensuring veth link ${host}:eth0 <-> ${leaf}:${leaf_veth}..."

    local host_has_eth0=0
    local leaf_has_veth=0
    if run_root nsenter -t "$host_pid" -n ip link show eth0 >/dev/null 2>&1; then
        host_has_eth0=1
    fi
    if docker exec "$leaf" ip link show "$leaf_veth" >/dev/null 2>&1; then
        leaf_has_veth=1
    fi

    if [ "$host_has_eth0" -eq 0 ] || [ "$leaf_has_veth" -eq 0 ]; then
        # Clean up any partial remnants before recreating the veth pair.
        run_root ip link del "$leaf_veth" 2>/dev/null || true
        run_root ip link del "$tmp_peer" 2>/dev/null || true
        if [ "$host_has_eth0" -eq 1 ]; then
            run_root nsenter -t "$host_pid" -n ip link del eth0 2>/dev/null || true
        fi
        if [ "$leaf_has_veth" -eq 1 ]; then
            docker exec "$leaf" ip link del "$leaf_veth" 2>/dev/null || true
        fi

        run_root ip link add "$leaf_veth" type veth peer name "$tmp_peer"
        run_root ip link set "$leaf_veth" netns "$leaf_pid"
        run_root ip link set "$tmp_peer" netns "$host_pid"
        run_root nsenter -t "$host_pid" -n ip link set "$tmp_peer" name eth0
    fi

    run_root nsenter -t "$host_pid" -n ip link set lo up
    run_root nsenter -t "$host_pid" -n ip link set eth0 down
    run_root nsenter -t "$host_pid" -n ip link set eth0 address "$host_mac"
    run_root nsenter -t "$host_pid" -n ip link set eth0 up
    run_root nsenter -t "$host_pid" -n ip addr replace "$host_cidr" dev eth0
    run_root nsenter -t "$host_pid" -n ip route replace default via "$ANYCAST_IP" dev eth0

    docker exec "$leaf" ip link set "$leaf_veth" master "$BRIDGE"
    docker exec "$leaf" ip link set "$leaf_veth" up
}

wait_for_frr_and_bgp() {
    local timeout=40
    local elapsed=0
    log "Waiting for FRR BGP L2VPN EVPN sessions to establish..."
    while [ "$elapsed" -lt "$timeout" ]; do
        local s1 s2
        s1="$(docker exec "$LEAF1_NAME" vtysh -c "show bgp l2vpn evpn summary json" 2>/dev/null || true)"
        s2="$(docker exec "$LEAF2_NAME" vtysh -c "show bgp l2vpn evpn summary json" 2>/dev/null || true)"
        if printf '%s' "$s1" | grep -q '"state":"Established"' && \
           printf '%s' "$s2" | grep -q '"state":"Established"'; then
            log "Both BGP L2VPN EVPN sessions are Established."
            return 0
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done
    printf '[setup-fabric] ERROR: Timed out waiting for BGP L2VPN EVPN sessions to establish\n' >&2
    docker exec "$LEAF1_NAME" vtysh -c "show bgp l2vpn evpn summary" || true
    docker exec "$LEAF2_NAME" vtysh -c "show bgp l2vpn evpn summary" || true
    exit 1
}

prime_host_learning() {
    log "Priming local ARP and EVPN MAC/IP learning via anycast gateway (${ANYCAST_IP})..."
    docker exec "$HOST1_NAME" ping -c 2 -W 2 "$ANYCAST_IP" >/dev/null
    docker exec "$HOST2_NAME" ping -c 2 -W 2 "$ANYCAST_IP" >/dev/null

    local timeout=20
    local elapsed=0
    while [ "$elapsed" -lt "$timeout" ]; do
        local r1 r2
        r1="$(docker exec "$LEAF1_NAME" vtysh -c "show bgp l2vpn evpn route" 2>/dev/null || true)"
        r2="$(docker exec "$LEAF2_NAME" vtysh -c "show bgp l2vpn evpn route" 2>/dev/null || true)"
        if printf '%s' "$r1" | grep -qi "$HOST2_MAC" && \
           printf '%s' "$r1" | grep -q "$HOST2_IP" && \
           printf '%s' "$r2" | grep -qi "$HOST1_MAC" && \
           printf '%s' "$r2" | grep -q "$HOST1_IP"; then
            log "Both leaves have learned remote EVPN type-2 MAC/IP routes."
            return 0
        fi
        # Re-ping gateway if ARP entry hasn't triggered zebra sync yet.
        docker exec "$HOST1_NAME" ping -c 1 -W 1 "$ANYCAST_IP" >/dev/null 2>&1 || true
        docker exec "$HOST2_NAME" ping -c 1 -W 1 "$ANYCAST_IP" >/dev/null 2>&1 || true
        sleep 1
        elapsed=$((elapsed + 1))
    done
    printf '[setup-fabric] WARNING: Remote EVPN type-2 MAC/IP routes not all visible within %ss\n' "$timeout" >&2
}

main() {
    require_cmd docker
    require_cmd ip
    require_cmd nsenter

    local leaf1_pid leaf2_pid host1_pid host2_pid
    leaf1_pid="$(get_container_pid "$LEAF1_NAME")"
    leaf2_pid="$(get_container_pid "$LEAF2_NAME")"
    host1_pid="$(get_container_pid "$HOST1_NAME")"
    host2_pid="$(get_container_pid "$HOST2_NAME")"

    configure_leaf "$LEAF1_NAME" "$leaf1_pid" "$LEAF1_IP" "$LEAF1_BR_MAC"
    configure_leaf "$LEAF2_NAME" "$leaf2_pid" "$LEAF2_IP" "$LEAF2_BR_MAC"

    attach_host_to_leaf "$HOST1_NAME" "$host1_pid" "$HOST1_CIDR" "$HOST1_MAC" "$LEAF1_NAME" "$leaf1_pid" "$HOST1_VETH"
    attach_host_to_leaf "$HOST2_NAME" "$host2_pid" "$HOST2_CIDR" "$HOST2_MAC" "$LEAF2_NAME" "$leaf2_pid" "$HOST2_VETH"

    wait_for_frr_and_bgp
    prime_host_learning
    log "FRR EVPN/VXLAN fabric setup complete."
}

main "$@"
