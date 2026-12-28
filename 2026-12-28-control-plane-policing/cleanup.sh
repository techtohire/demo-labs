#!/bin/bash
set -eu
cd "$(dirname "$0")"
docker compose -p copp-demo down -v
docker container ls -a --filter label=com.docker.compose.project=copp-demo
docker network ls --filter label=com.docker.compose.project=copp-demo
docker volume ls --filter label=com.docker.compose.project=copp-demo
