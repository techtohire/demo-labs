#!/bin/bash
set -eu
for n in lldp-demo-leaf lldp-demo-edge; do
 if [ "$(docker inspect -f '{{index .Config.Labels "lldp-demo.owner"}}' "$n" 2>/dev/null || true)" = direct ]; then docker rm -f "$n"; fi
done
if [ "$(docker network inspect -f '{{index .Labels "lldp-demo.owner"}}' lldp-demo-net 2>/dev/null || true)" = direct ]; then docker network rm lldp-demo-net; fi
docker ps -a --filter name=lldp-demo-
docker network ls --filter name=lldp-demo-net
docker volume ls --filter name=lldp-demo-
docker images alpine:3.22
