# Type the relevant commands directly on each Alpine host console.
# SRC
hostname SRC
ip addr add 10.10.10.10/24 dev eth0
ip route add default via 10.10.10.1
# RX-JOIN
hostname RX-JOIN
ip addr add 10.10.10.20/24 dev eth0
ip route add default via 10.10.10.1
# RX-NOJOIN
hostname RX-NOJOIN
ip addr add 10.10.10.30/24 dev eth0
ip route add default via 10.10.10.1
