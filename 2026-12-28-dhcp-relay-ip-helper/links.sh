#!/bin/sh
set -eu
for side in client server; do
  unshare -n sleep infinity </dev/null >/dev/null 2>&1 &
  echo $! > /run/$side
  sleep 0.2
  ip link add $side type veth peer name eth1 netns $!
  ip link set $side up
  sh in $side ip link set lo up
  sh in $side ip link set eth1 up
done
ip addr add 10.44.1.1/24 dev client
ip addr add 10.44.2.1/24 dev server
sh in server ip addr add 10.44.2.10/24 dev eth1
sh in server ip route add 10.44.1.0/24 via 10.44.2.1
