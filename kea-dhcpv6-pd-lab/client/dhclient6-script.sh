#!/bin/sh
set -eu

ONLINK_SUBNET="${ONLINK_SUBNET:-2001:db8:1:1::/64}"
LAN_IF="${LAN_IF:-lan0}"
WAN_IF="${interface:-eth0}"

log() {
    printf '[dhclient6-script] %s\n' "$*" >&2
}

derive_lan_addr() {
    prefix="$1"
    net="${prefix%%/*}"
    case "$net" in
        *::) printf '%s1/64\n' "$net" ;;
        *)   printf '%s::1/64\n' "$net" ;;
    esac
}

ensure_lan_interface() {
    if ! ip link show "${LAN_IF}" >/dev/null 2>&1; then
        ip link add "${LAN_IF}" type dummy
    fi
    ip link set "${LAN_IF}" up
    sysctl -w "net.ipv6.conf.${LAN_IF}.disable_ipv6=0" >/dev/null 2>&1 || true
}

ensure_onlink_route() {
    ip -6 route replace "${ONLINK_SUBNET}" dev "${WAN_IF}"
}

case "${reason:-}" in
    PREINIT6)
        ip link set "${WAN_IF}" up
        ensure_onlink_route
        log "PREINIT6: interface ${WAN_IF} ready with on-link route ${ONLINK_SUBNET}"
        ;;

    BOUND6|RENEW6|REBIND6)
        if [ -n "${new_ip6_address:-}" ]; then
            prefixlen="${new_ip6_prefixlen:-128}"
            if [ -n "${old_ip6_address:-}" ] && [ "${old_ip6_address}" != "${new_ip6_address}" ]; then
                ip -6 addr del "${old_ip6_address}/${old_ip6_prefixlen:-128}" dev "${WAN_IF}" 2>/dev/null || true
            fi
            if [ -n "${new_max_life:-}" ] && [ -n "${new_preferred_life:-}" ]; then
                ip -6 addr replace "${new_ip6_address}/${prefixlen}" dev "${WAN_IF}" nodad \
                    valid_lft "${new_max_life}" preferred_lft "${new_preferred_life}"
            else
                ip -6 addr replace "${new_ip6_address}/${prefixlen}" dev "${WAN_IF}" nodad
            fi
            ensure_onlink_route
            log "${reason}: configured IA_NA ${new_ip6_address}/${prefixlen} on ${WAN_IF}"
        fi

        if [ -n "${new_ip6_prefix:-}" ]; then
            ensure_lan_interface
            if [ -n "${old_ip6_prefix:-}" ] && [ "${old_ip6_prefix}" != "${new_ip6_prefix}" ]; then
                old_lan_addr="$(derive_lan_addr "${old_ip6_prefix}")"
                ip -6 addr del "${old_lan_addr}" dev "${LAN_IF}" 2>/dev/null || true
            fi
            new_lan_addr="$(derive_lan_addr "${new_ip6_prefix}")"
            ip -6 addr replace "${new_lan_addr}" dev "${LAN_IF}" nodad
            log "${reason}: configured IA_PD ${new_ip6_prefix} -> ${new_lan_addr} on ${LAN_IF}"
        fi
        ;;

    DEPREF6)
        if [ -n "${new_ip6_address:-}" ]; then
            ip -6 addr change "${new_ip6_address}/${new_ip6_prefixlen:-128}" dev "${WAN_IF}" preferred_lft 0 2>/dev/null || true
            log "DEPREF6: deprecated ${new_ip6_address} on ${WAN_IF}"
        fi
        ;;

    EXPIRE6|RELEASE6)
        if [ -n "${old_ip6_address:-}" ]; then
            ip -6 addr del "${old_ip6_address}/${old_ip6_prefixlen:-128}" dev "${WAN_IF}" 2>/dev/null || true
            ensure_onlink_route
            log "${reason}: removed IA_NA ${old_ip6_address} from ${WAN_IF}"
        fi
        if [ -n "${old_ip6_prefix:-}" ]; then
            old_lan_addr="$(derive_lan_addr "${old_ip6_prefix}")"
            ip -6 addr del "${old_lan_addr}" dev "${LAN_IF}" 2>/dev/null || true
            log "${reason}: removed IA_PD address ${old_lan_addr} from ${LAN_IF}"
        fi
        ;;

    STOP6)
        log "STOP6: dhclient stopped without releasing lease"
        ;;

    *)
        log "Unhandled reason: ${reason:-<empty>}"
        ;;
esac

exit 0
