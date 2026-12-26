#!/bin/bash
set -eu
docker compose exec -T edge vtysh \
 -c 'configure terminal' \
 -c 'route-map ROV deny 10' \
 -c 'match rpki invalid' \
 -c 'exit' \
 -c 'route-map ROV permit 20' \
 -c 'exit' \
 -c 'router bgp 65010' \
 -c 'address-family ipv4 unicast' \
 -c 'neighbor 10.245.71.3 route-map ROV in' \
 -c 'end' \
 -c 'clear bgp ipv4 unicast 10.245.71.3 soft in'
