#!/bin/bash
set -eu
pid() {
  docker inspect -f '{{.State.Pid}}' "salt-v2-demo-$1"
}
edge=$(pid edge)
probe=$(pid probe)
target=$(pid target)
for n in "$edge" "$probe" "$target"; do
  test "$n" -gt 1
  test "$(readlink /proc/$n/ns/net)" != "$(readlink /proc/self/ns/net)"
done
router() { nsenter -t "$edge" -n ip "$@"; }
link() {
  router link add "$1" type veth peer name eth0 netns "$2"
  router addr add "$3.2/24" dev "$1"
  router link set "$1" up
  nsenter -t "$2" -n ip addr add "$3.3/24" dev eth0
  nsenter -t "$2" -n ip link set eth0 up
}
link lan0 "$probe" 10.203.71
link lan1 "$target" 10.203.72
router route add blackhole 192.0.2.0/24
nsenter -t "$probe" -n ip route add 192.0.2.9/32 via 10.203.71.2
nsenter -t "$target" -n ip addr add 192.0.2.9/32 dev lo
nsenter -t "$target" -n ip route add 10.203.71.0/24 via 10.203.72.2
