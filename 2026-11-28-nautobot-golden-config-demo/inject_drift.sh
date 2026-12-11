#!/usr/bin/env bash
set -euo pipefail
docker exec clab-gc-lab-routers-rtr-edge-01 vtysh \
  -c "configure terminal" \
  -c "no log syslog informational" \
  -c "ip route 203.0.113.128/25 Null0" \
  -c "end"
docker exec clab-gc-lab-routers-rtr-edge-01 vtysh -c "show running-config"
