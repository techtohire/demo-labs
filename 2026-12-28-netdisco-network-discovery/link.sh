set -eu
oak=$(docker inspect -f '{{.State.Pid}}' netdisco-demo-oak)
pine=$(docker inspect -f '{{.State.Pid}}' netdisco-demo-pine)
test "$oak" -gt 1
test "$pine" -gt 1
nsenter -t "$oak" -n ip link add swp1 type veth peer name swp1 netns "$pine"
