#!/bin/sh
set -eu
if [ "$(docker inspect -f '{{index .Config.Labels "lesson"}}' dhcpdai-demo-switch 2>/dev/null || true)" = dhcpdai-demo ]; then
 docker rm -f dhcpdai-demo-switch
fi
if [ "$(docker network inspect -f '{{index .Labels "lesson"}}' dhcpdai-demo-net 2>/dev/null || true)" = dhcpdai-demo ]; then
 docker network rm dhcpdai-demo-net
fi
docker ps -a --filter name=dhcpdai-demo
docker network ls --filter name=dhcpdai-demo
docker volume ls --filter name=dhcpdai-demo
