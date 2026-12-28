#!/bin/sh
set -eu
cd "$(dirname "$0")"
docker compose -p keepalived-demo down -v
docker ps -a --filter name=keepalived-demo-
docker network ls --filter name=keepalived-demo-
docker volume ls --filter name=keepalived-demo-
