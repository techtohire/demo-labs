#!/bin/sh
set -eu
case "$1" in
 office) peer=client; lane=11;;
 main) peer=server; lane=12;;
 spare) peer=server; lane=13;;
 *) exit 2;;
esac
node_pid(){
 docker inspect -f '{{.State.Pid}}' "salt-demo-$1"
}
r=$(node_pid router)
p=$(node_pid "$peer")
test "$p" -gt 1
test "$r" -gt 1
port=$1'0'
nsenter -t "$r" -n ip link add "$port" type veth peer name "$port" netns "$p"
address(){
 nsenter -t "$1" -n ip addr add "10.193.$lane.$2/24" dev "$port"
 nsenter -t "$1" -n ip link set "$port" up

}
address "$r" 2
address "$p" 10
nsenter -t "$r" -n ip -br -4 addr show "$port"
nsenter -t "$p" -n ip -br -4 addr show "$port"
