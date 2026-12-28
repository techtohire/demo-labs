set -eu
n=dhcpdai-v2-demo
if docker container inspect "$n-switch" >/dev/null 2>&1; then
 test "$(docker inspect -f '{{index .Config.Labels "owner"}}' "$n-switch")" = "$n"
 docker rm -f "$n-switch"
fi
if docker network inspect "$n-net" >/dev/null 2>&1; then
 test "$(docker network inspect -f '{{index .Labels "owner"}}' "$n-net")" = "$n"
 docker network rm "$n-net"
fi
date -u
docker ps -a --filter name=$n
docker network ls --filter name=$n
docker volume ls --filter name=$n
echo "Used baseline python:3.12-alpine. No image pulls or host listeners."