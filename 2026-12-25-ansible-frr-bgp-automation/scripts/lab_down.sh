#!/usr/bin/env bash
# Stop and delete every container and network created for this lab.
set -uo pipefail
cd "$(dirname "$0")/.."
docker compose -p ansible-frr-bgp down -v --remove-orphans
# veth ends disappear with their containers; remove any stray helper container.
for c in $(docker ps -aq --filter label=lab=ansible-frr-bgp); do docker rm -f "$c"; done
for n in $(docker network ls -q --filter label=lab=ansible-frr-bgp); do docker network rm "$n"; done
echo "--- docker ps -a (lab) ---"
docker ps -a --filter label=lab=ansible-frr-bgp
docker ps -a --filter name=frr-bgp
echo "--- docker network ls (lab) ---"
docker network ls --filter label=lab=ansible-frr-bgp
echo "--- docker volume ls (lab) ---"
docker volume ls --filter label=lab=ansible-frr-bgp
echo "Cleanup finished."
