#!/bin/bash
set -eu
docker compose -p rpki-frr-demo down -v --remove-orphans
for kind in 'ps -a' 'network ls' 'volume ls'; do
 echo "docker $kind --filter label=lab=rpki-frr-demo"
 docker $kind --filter label=lab=rpki-frr-demo
 test -z "$(docker $kind -q --filter label=lab=rpki-frr-demo)"
 test -z "$(docker $kind -q --filter label=com.docker.compose.project=rpki-frr-demo)"
done
