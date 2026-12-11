#!/usr/bin/env bash
set -euo pipefail

# Stage FRR configs with proper ownership so FRR daemons and vtysh can read them cleanly.
if [ -d /etc/frr-config ]; then
    install -o frr -g frr -m 0644 /etc/frr-config/daemons /etc/frr/daemons
    install -o frr -g frr -m 0640 /etc/frr-config/frr.conf /etc/frr/frr.conf
    install -o frr -g frrvty -m 0640 /etc/frr-config/vtysh.conf /etc/frr/vtysh.conf
fi

# Create Linux kernel l3mdev VRF devices and bring them UP.
ensure_vrf() {
    local vrf_name="$1"
    local table_id="$2"

    if ! ip link show dev "${vrf_name}" >/dev/null 2>&1; then
        ip link add "${vrf_name}" type vrf table "${table_id}"
    fi
    ip link set dev "${vrf_name}" up
}

# Find the container interface carrying the expected Docker bootstrap IP,
# rename it deterministically, flush the bootstrap IP, enslave it to its VRF,
# and assign the tenant subnet gateway IP.
configure_iface() {
    local bootstrap_ip="$1"
    local target_name="$2"
    local vrf_name="$3"
    local tenant_cidr="$4"
    local cur_iface=""

    if ip link show dev "${target_name}" >/dev/null 2>&1; then
        cur_iface="${target_name}"
    else
        for _ in $(seq 1 20); do
            cur_iface="$(ip -o -4 addr show | awk -v ip="${bootstrap_ip}" '$4 ~ "^"ip"/" {print $2; exit}')"
            if [ -n "${cur_iface}" ]; then
                break
            fi
            sleep 0.25
        done
        if [ -z "${cur_iface}" ]; then
            echo "ERROR: could not find interface with bootstrap IP ${bootstrap_ip} for ${target_name}" >&2
            ip -o -4 addr show >&2
            exit 1
        fi
    fi

    ip link set dev "${cur_iface}" down
    ip -4 addr flush dev "${cur_iface}"
    if [ "${cur_iface}" != "${target_name}" ]; then
        ip link set dev "${cur_iface}" name "${target_name}"
    fi
    ip link set dev "${target_name}" master "${vrf_name}"
    ip addr add "${tenant_cidr}" dev "${target_name}"
    ip link set dev "${target_name}" up
}

ensure_vrf vrf-red 100
ensure_vrf vrf-blue 200

configure_iface 172.30.10.2 eth-red      vrf-red  198.51.100.1/24
configure_iface 172.30.11.2 eth-red-svc  vrf-red  203.0.113.1/24
configure_iface 172.30.20.2 eth-blue     vrf-blue 198.51.100.1/24
configure_iface 172.30.21.2 eth-blue-svc vrf-blue 192.0.2.1/24

# Disable reverse-path filtering on all tenant/VRF interfaces where writable so
# asymmetric inter-VRF return traffic is not dropped (also configured via compose sysctls).
for rp_path in \
    /proc/sys/net/ipv4/conf/all/rp_filter \
    /proc/sys/net/ipv4/conf/default/rp_filter \
    /proc/sys/net/ipv4/conf/eth-red/rp_filter \
    /proc/sys/net/ipv4/conf/eth-red-svc/rp_filter \
    /proc/sys/net/ipv4/conf/eth-blue/rp_filter \
    /proc/sys/net/ipv4/conf/eth-blue-svc/rp_filter \
    /proc/sys/net/ipv4/conf/vrf-red/rp_filter \
    /proc/sys/net/ipv4/conf/vrf-blue/rp_filter; do
    if [ -w "${rp_path}" ]; then
        echo 0 > "${rp_path}"
    fi
done

# Scoped return-path policy rule above the l3mdev rule (pref 1000) so replies
# from the leaked RED service (203.0.113.10) return cleanly to blue-host
# (198.51.100.20) in table 200 without leaking any BLUE routes into vrf-red.
ip rule del pref 500 2>/dev/null || true
ip rule add pref 500 iif eth-red-svc from 203.0.113.0/24 to 198.51.100.20/32 lookup 200

exec /usr/lib/frr/docker-start
