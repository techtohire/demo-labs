#!/bin/bash
set -eu
docker compose exec -T edge vtysh -c 'show rpki cache-connection' \
 -c 'show rpki prefix-table' -c 'show bgp ipv4 unicast' -c 'show ip route bgp'
