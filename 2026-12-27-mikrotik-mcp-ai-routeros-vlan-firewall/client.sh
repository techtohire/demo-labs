set -eu
name=$1
tag=$2
unshare -n sleep infinity </dev/null >/dev/null 2>&1 &
pid=$!
echo "$pid" > /tmp/"$name"
sleep 1
ip link add link trunk name "$name" type vlan id "$tag"
ip link set "$name" netns "$pid"
nsenter -t "$pid" -n ip link set "$name" up
nsenter -t "$pid" -n ip address add "10.55.$tag.2/24" dev "$name"
nsenter -t "$pid" -n ip route add default via "10.55.$tag.1"
nsenter -t "$pid" -n ip -4 -brief address show "$name"
