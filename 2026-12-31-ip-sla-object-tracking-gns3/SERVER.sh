ip addr add 10.10.3.2/30 dev eth0
ip addr add 10.10.4.2/30 dev eth1
ip addr add 10.10.100.10/32 dev lo
ip link set eth0 up
ip link set eth1 up
ip route add 10.10.0.0/30 via 10.10.3.1
ip route add 10.10.1.0/30 via 10.10.3.1
sysctl -w net.ipv4.conf.all.rp_filter=0
sysctl -w net.ipv4.conf.eth0.rp_filter=0
sysctl -w net.ipv4.conf.eth1.rp_filter=0
iperf3 -s -B 10.10.100.10 -D
ip addr show eth0
ip addr show eth1
ip addr show lo
ip route
command -v iperf3
