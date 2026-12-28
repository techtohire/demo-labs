#!/bin/bash
node() {
 docker run -d --name "lldp-demo-$1" --hostname "$1" --label lldp-demo.owner=direct --network lldp-demo-net --cap-add NET_ADMIN alpine:3.22 sleep infinity
}
leaf() { docker exec lldp-demo-leaf "$@"; }
edge() { docker exec lldp-demo-edge "$@"; }
wire() {
 local a b
 a=$(docker inspect -f '{{.State.Pid}}' lldp-demo-leaf) || return
 b=$(docker inspect -f '{{.State.Pid}}' lldp-demo-edge) || return
 ip link add swp1 netns "$a" type veth peer name uplink netns "$b"
}
