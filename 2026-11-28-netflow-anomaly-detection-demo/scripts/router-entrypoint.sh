#!/usr/bin/env bash
set -euo pipefail

# Enable IPv4 forwarding on the lab router
sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true

# Find the interface connected to client-net (192.0.2.0/24)
CLIENT_IF=$(ip -o -4 addr show | awk '$4 ~ /^192\.0\.2\./ {print $2; exit}')
COLLECTOR_ADDR="${FLOW_COLLECTOR:-203.0.113.10:2055}"
FLOW_VERSION="${FLOW_VERSION:-10}"

echo "[lab-router] IPv4 forwarding enabled"
echo "[lab-router] Exporting IPFIX/NetFlow (v${FLOW_VERSION}) from ${CLIENT_IF} to ${COLLECTOR_ADDR}"

# Export IPFIX (v10, RFC 7011) with short lab timers so flows appear rapidly in Grafana
exec softflowd -d \
  -i "${CLIENT_IF}" \
  -n "${COLLECTOR_ADDR}" \
  -v "${FLOW_VERSION}" \
  -t maxlife=10 \
  -t expint=3 \
  -t general=6 \
  -t tcp=6 \
  -t tcp.fin=2 \
  -t tcp.rst=2 \
  -t udp=5 \
  -t icmp=5
