#!/bin/sh
set -eu
docker compose -p keepalived-v2-demo down -v
docker ps -a --filter name=keepalived-v2-demo-
docker network ls --filter name=keepalived-v2-demo
docker volume ls --filter name=keepalived-v2-demo
docker images 'keepalived-v2-demo*'
