# Type on SRC console
hostname src
ip addr add 10.10.10.10/24 dev eth0
ip link set eth0 up
ip route add default via 10.10.10.1
# Type on RX-JOIN console
hostname rx-join
ip addr add 10.10.10.20/24 dev eth0
ip link set eth0 up
ip route add default via 10.10.10.1
# Type on RX-NOJOIN console
hostname rx-nojoin
ip addr add 10.10.10.30/24 dev eth0
ip link set eth0 up
ip route add default via 10.10.10.1
