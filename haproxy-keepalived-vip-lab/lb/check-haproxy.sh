#!/bin/sh
set -eu

SOCK="/var/run/haproxy.sock"

# Verify HAProxy process is running
if ! pgrep -x haproxy >/dev/null 2>&1; then
    exit 1
fi

# Verify HAProxy stats socket exists and responds cleanly
if [ ! -S "$SOCK" ]; then
    exit 1
fi

echo "show info" | socat -T 1 stdio "UNIX-CONNECT:${SOCK}" 2>/dev/null | grep -q '^Name: HAProxy'
