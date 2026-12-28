#!/bin/sh
set -eu
ip link add sw type bridge
ip link set sw up
for pair in server:1 client:2 test:3; do
 name=${pair%:*}
 n=${pair#*:}
 ip netns add "$name"
 ip link add "p$n" type veth peer name eth0lab
 ip link set eth0lab netns "$name"
 ip -n "$name" link set eth0lab name lan
 ip -n "$name" link set lan address "02:00:00:00:00:0$n" up
 ip link set "p$n" master sw up
 tc qdisc add dev "p$n" clsact
done
ip -n server addr add 10.77.0.1/24 dev lan
ip -n test addr add 10.77.0.9/24 dev lan
bridge link show
