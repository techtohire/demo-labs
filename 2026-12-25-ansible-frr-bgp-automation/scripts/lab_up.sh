#!/usr/bin/env bash
# Start the ephemeral FRR lab and wire the point-to-point links.
set -euo pipefail
cd "$(dirname "$0")/.."
IMAGE=quay.io/frrouting/frr:10.7.1

for r in r1 r2 r3 r4; do
  mkdir -p "configs/$r"
  cp -f frr/daemons frr/vtysh.conf "configs/$r/"
  rm -f "configs/$r/frr.conf"
done

docker compose -p ansible-frr-bgp up -d
sleep 3

pid_of() { docker inspect -f '{{.State.Pid}}' "frr-bgp-$1"; }

# helper runs in the WSL host namespaces so it can create veth pairs and
# move each end into a router container's network namespace.
helper() {
  docker run --rm --privileged --pid=host --network host --label lab=ansible-frr-bgp \
    --entrypoint sh "$IMAGE" -c "$1"
}

# link <routerA> <ifname on A> <routerB> <ifname on B>
link() {
  local a=$1 ia=$2 b=$3 ib=$4
  local ta="fb-$a-$b" tb="fb-$b-$a"
  helper "ip link add $ta type veth peer name $tb && ip link set $ta netns $(pid_of $a) && ip link set $tb netns $(pid_of $b)"
  docker exec "frr-bgp-$a" sh -c "ip link set $ta name $ia && ip link set $ia up"
  docker exec "frr-bgp-$b" sh -c "ip link set $tb name $ib && ip link set $ib up"
  echo "linked $a:$ia <-> $b:$ib"
}

link r1 eth-r2 r2 eth-r1
link r1 eth-r3 r3 eth-r1
link r2 eth-r3 r3 eth-r2
link r2 eth-r4 r4 eth-r2
link r3 eth-r4 r4 eth-r3

for r in r1 r2 r3 r4; do
  docker exec "frr-bgp-$r" sysctl -qw net.ipv4.ip_forward=1
done

echo
docker ps --filter label=lab=ansible-frr-bgp --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
echo
echo "Lab is up with links wired and no IP addressing or BGP yet. Apply the baseline with Ansible."
