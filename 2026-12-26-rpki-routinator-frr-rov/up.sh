#!/bin/bash
set -eu
docker compose up -d
for i in {1..60}; do
 if docker compose exec -T edge vtysh -c 'show bgp ipv4 unicast' 2>/dev/null | grep -q '^V.*192.0.2.0'; then
  docker compose ps --format '{{.Service}} {{.State}}'
  exit 0
 fi
 sleep 1
done
echo 'Timed out waiting for a validated route' >&2
exit 1
