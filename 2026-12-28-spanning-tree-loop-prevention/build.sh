#!/bin/sh
set -eu
for side in west east; do
  ip link add "$side" type bridge stp_state 1 forward_delay 400 hello_time 100 max_age 600 ageing_time 1200
  ip link set "$side" up
done
ip link set west type bridge priority 4096
ip link set east type bridge priority 8192
for n in 1 2; do
  ip link add west$n type veth peer name east$n
  ip link set west$n master west
  ip link set east$n master east
  bridge link set dev east$n cost $((n * 10))
  ip link set west$n up
  ip link set east$n up
done
host() {
  ip netns add "$1"
  ip link add "$1" type veth peer name wire netns "$1"
  ip link set "$1" master "$2"
  ip link set "$1" up
  ip -n "$1" addr add "$3/24" dev wire
  ip -n "$1" link set wire up
}
host red west 10.7.0.1
host blue east 10.7.0.2
