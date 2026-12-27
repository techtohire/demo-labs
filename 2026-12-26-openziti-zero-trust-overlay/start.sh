#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")"
source tools.sh
if [ -n "$(docker ps -aq --filter label=lab=openziti-ztna-demo)" ] ||
   [ -n "$(docker network ls -q --filter label=lab=openziti-ztna-demo)" ] ||
   [ -n "$(docker volume ls -q --filter label=lab=openziti-ztna-demo)" ]; then
  echo 'Lab resources already exist. Check them before starting again.' >&2
  exit 1
fi
trap 'cleanup' ERR
dc up -d --no-build
ready
router_up
ssh_setup
for node in host client; do
  ziti edge create identity "$node" -a "${node}s" -o "$node.jwt"
  token "$node"
  run "$node" bash -ec "umask 077; ziti edge enroll $node.jwt -o $node.json --rm"
done
service_pair web
service_pair ssh
publish
grant
for n in {1..30}; do
  if web 2>/dev/null && shell 2>/dev/null; then
    ziti edge list edge-routers
    advise client
    ports
    exit 0
  fi
  sleep 1
done
echo 'The overlay did not become ready.' >&2
cleanup
exit 1
