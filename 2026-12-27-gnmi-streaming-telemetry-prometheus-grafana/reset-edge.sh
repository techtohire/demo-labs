#!/bin/sh
# Recreate only the point-to-point client link, leaving gNMI connected.
set -eu
c=$(docker inspect -f '{{.State.Pid}}' "$(docker compose ps -q client)")
m=$(docker inspect -f '{{.State.Pid}}' "$(docker compose ps -q monitored)")
nsenter -t "$m" -n ip link delete edge
nsenter -t "$m" -n ip link add edge type veth peer name eth0 netns "$c"
nsenter -t "$m" -n ip addr add 10.73.1.2/24 dev edge
nsenter -t "$c" -n ip addr add 10.73.1.10/24 dev eth0
nsenter -t "$m" -n ip link set edge up
nsenter -t "$c" -n ip link set eth0 up
nsenter -t "$c" -n ip route add default via 10.73.1.2
