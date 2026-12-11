#!/bin/sh
set -eu

HOST_NAME="${HOST_NAME:-site-host}"
GATEWAY_IP="${GATEWAY_IP:?GATEWAY_IP must be set}"
HTTP_SERVER="${HTTP_SERVER:-0}"

echo "[${HOST_NAME}] Setting default route via ${GATEWAY_IP}..."
ip route replace default via "${GATEWAY_IP}"

if [ "${HTTP_SERVER}" = "1" ]; then
    mkdir -p /srv/www
    printf 'site-b-host ok\n' > /srv/www/index.html
    echo "[${HOST_NAME}] Starting HTTP responder on 0.0.0.0:8080..."
    exec /usr/sbin/httpd -f -p 0.0.0.0:8080 -h /srv/www
else
    echo "[${HOST_NAME}] Ready."
    trap 'exit 0' TERM INT
    while :; do
        sleep 5 &
        wait $!
    done
fi
