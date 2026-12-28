set -eu
for pair in client:1 server:2 test:3; do
 role=${pair%:*}
 port=p${pair#*:}
 ip netns add "$role"
 ip link add "$port" type veth peer name lan netns "$role"
 ip link set "$port" up
 ip -n "$role" link set lo up
 ip -n "$role" link set lan address "02:00:00:00:00:0${pair#*:}" up
 ip netns exec "$role" ethtool -K lan tx off >/dev/null
done
ip -n server addr add 192.0.2.1/24 dev lan
ip -n test addr add 192.0.2.3/24 dev lan
ip -br link show type veth
