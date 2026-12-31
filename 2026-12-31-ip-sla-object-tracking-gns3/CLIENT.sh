ip addr add 10.10.0.2/30 dev eth0
ip link set eth0 up
ip route add default via 10.10.0.1
ip addr show eth0
ip route
command -v iperf3
