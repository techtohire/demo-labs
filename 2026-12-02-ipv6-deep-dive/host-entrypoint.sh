#!/usr/bin/env bash
set -euo pipefail

# Remove Docker's bootstrap ULA address and default route so only RFC 4862 SLAAC / lab prefixes are present
ip -6 addr flush dev eth0 scope global 2>/dev/null || true
ip -6 route del default dev eth0 2>/dev/null || true

# Use EUI-64 interface identifier generation for deterministic, RFC 5952-readable lab addresses
ip link set dev eth0 addrgenmode eui64 2>/dev/null || true

if [ "${HOST_ROLE:-slaac}" = "server" ]; then
    sysctl -w net.ipv6.conf.eth0.accept_ra=0 >/dev/null 2>&1 || true
    sysctl -w net.ipv6.conf.eth0.autoconf=0 >/dev/null 2>&1 || true
    ip -6 addr replace "${STATIC_IPV6}" dev eth0
    ip -6 route replace default via "${DEFAULT_GW_IPV6}" dev eth0
else
    # SLAAC host on Link A: accept Router Advertisements from r1 and form SLAAC address + default route
    sysctl -w net.ipv6.conf.eth0.accept_ra=1 >/dev/null 2>&1 || true
    sysctl -w net.ipv6.conf.eth0.autoconf=1 >/dev/null 2>&1 || true
    sysctl -w net.ipv6.conf.eth0.accept_ra_defrtr=1 >/dev/null 2>&1 || true
    sysctl -w net.ipv6.conf.eth0.accept_ra_pinfo=1 >/dev/null 2>&1 || true
    sysctl -w net.ipv6.conf.eth0.use_tempaddr=0 >/dev/null 2>&1 || true
    # Wait briefly for r1 zebra to finish booting, then send a Router Solicitation
    sleep 2
    rdisc6 -1 -q eth0 >/dev/null 2>&1 || true
fi

exec sleep infinity
