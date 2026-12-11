FROM alpine:3.21

RUN apk add --no-cache \
    wpa_supplicant \
    iproute2 \
    iputils \
    busybox-extras \
    tcpdump \
    bash

COPY entrypoint.sh /usr/local/bin/entrypoint.sh

RUN cat <<'EOF' > /usr/local/bin/udhcpc-lan0.sh
#!/usr/bin/env bash
set -euo pipefail

ACTION="${1:-}"
IFACE="${interface:-lan0}"

case "${ACTION}" in
    deconfig)
        ip -4 addr flush dev "${IFACE}" 2>/dev/null || true
        ;;
    bound|renew)
        PREFIX="${mask:-}"
        if [ -z "${PREFIX}" ] && [ -n "${subnet:-}" ]; then
            PREFIX="${subnet}"
        fi
        PREFIX="${PREFIX:-24}"

        ip -4 addr flush dev "${IFACE}" 2>/dev/null || true
        if [ -n "${broadcast:-}" ]; then
            ip addr add "${ip}/${PREFIX}" broadcast "${broadcast}" dev "${IFACE}"
        else
            ip addr add "${ip}/${PREFIX}" dev "${IFACE}"
        fi

        # Set default route via VLAN SVI without touching the eth0 172.28.0.0/24 underlay route
        if [ -n "${router:-}" ]; then
            FIRST_ROUTER="${router%% *}"
            ip route replace default via "${FIRST_ROUTER}" dev "${IFACE}"
        fi
        ;;
esac
EOF

RUN chmod +x /usr/local/bin/entrypoint.sh /usr/local/bin/udhcpc-lan0.sh \
    && mkdir -p /var/run/wpa_supplicant /var/log

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
