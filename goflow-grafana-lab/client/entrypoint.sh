#!/bin/sh
set -eu

if [ -n "${DEFAULT_GW:-}" ]; then
    ip route replace default via "${DEFAULT_GW}"
    echo "Configured default route via ${DEFAULT_GW}"
fi

if [ -n "${TCP_SINK_PORTS:-}" ]; then
    exec python3 /usr/local/bin/tcp_sink.py "${TCP_SINK_PORTS}"
fi

trap 'exit 0' TERM INT
while true; do
    sleep 3600 &
    wait $!
done
