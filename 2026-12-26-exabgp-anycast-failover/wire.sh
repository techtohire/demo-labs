#!/usr/bin/env bash
# Create every link directly inside a lab namespace.
set -euo pipefail
pid() {
    local id="exabgp-anycast-demo-$1-1"
    test "$(docker inspect -f '{{index .Config.Labels "lab"}}' "$id")" = exabgp-anycast-demo
    docker inspect -f '{{.State.Pid}}' "$id"
}
router=$(pid edge)
edge_ip() { nsenter -t "$router" -n ip "$@"; }
link() {
    local endpoint=$1 subnet=$2 target br=br-$1 port=to-$1
    target=$(pid "$endpoint")
    edge_ip link add "$br" type bridge
    edge_ip link add "$port" type veth peer name eth0 netns "$target"
    edge_ip link set "$port" master "$br"
    edge_ip link set "$port" up
    edge_ip addr add "10.77.$subnet.2/29" dev "$br"
    edge_ip link set "$br" up
    nsenter -t "$target" -n ip addr add "10.77.$subnet.3/29" dev eth0
    nsenter -t "$target" -n ip link set eth0 up
    echo "$br  10.77.$subnet.2/29  --  $endpoint  10.77.$subnet.3/29"
}
link client 0
link a 1
link b 2
