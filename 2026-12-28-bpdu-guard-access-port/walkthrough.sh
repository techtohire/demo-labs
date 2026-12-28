#!/bin/bash
set -eu
[[ -f /run/bpduguard-private ]] || exit 1
set -x
ip -br link
ip -V
tcpdump --version
ip link add sw type bridge stp_state 1 forward_delay 2
ip addr add 192.0.2.1/24 dev sw
ip link set sw up
ip netns add desk
ip link add access type veth peer name wire netns desk
ip link set access master sw
bridge link set dev access guard on
ip link set access up
ip -n desk link add jack type bridge priority 4096
ip -n desk link set wire master jack
ip -n desk addr add 192.0.2.2/24 dev jack
ip -n desk link set jack up
ip -n desk link set wire up
ip netns add peer
ip link add stable type veth peer name eth0 netns peer
ip link set stable master sw
ip link set stable up
ip -n peer addr add 192.0.2.3/24 dev eth0
ip -n peer link set eth0 up
sleep 5
bridge -d link show dev access
bridge -d link show dev stable
bridge link show
ip netns exec desk ping -c 3 192.0.2.3
bridge fdb show br sw dynamic
ip -n desk -br link show wire
timeout 3 tcpdump -Q in -ni access -c 1 stp || test $? -eq 124
timeout 120 tcpdump -Q in -ni access -c 1 -w /run/guard.pcap stp &
sleep 1
ip -n desk link set jack type bridge stp_state 1
wait
tcpdump -ennvv -r /run/guard.pcap
bridge -d link show dev access
bridge link show
ip netns exec desk ping -c 2 -W 1 192.0.2.3 || test $? -eq 1
ip netns exec peer ping -c 2 192.0.2.1
ip -n desk link set jack type bridge stp_state 0
timeout 3 tcpdump -Q in -ni access -c 1 stp || test $? -eq 124
bridge link show dev access
ip link set access down
ip link set access up
bridge link show dev access
sleep 5
bridge -d link show dev access
ip netns exec desk ping -c 3 192.0.2.3
bridge fdb show br sw dynamic
bridge -d link show dev access
bridge link show
ip netns exec desk ping -c 3 192.0.2.3
