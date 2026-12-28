#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -n "$(docker ps -aq --filter name=keepalived-demo-)" ] || [ -n "$(docker network ls -q --filter name=keepalived-demo-)" ]; then
    echo "A lab with this name already exists. Stop here."
    exit 1
fi
trap 'sh cleanup.sh' EXIT
trap 'exit 1' HUP INT TERM
set -x
docker compose -p keepalived-demo up -d
docker exec keepalived-demo-a apk add --no-cache keepalived tcpdump
docker exec keepalived-demo-a install -D -m 644 /lab/a.conf /etc/keepalived/keepalived.conf
docker exec keepalived-demo-a keepalived -t
docker exec keepalived-demo-b apk add --no-cache keepalived tcpdump
docker exec keepalived-demo-b install -D -m 644 /lab/b.conf /etc/keepalived/keepalived.conf
docker exec keepalived-demo-b keepalived -t
docker exec keepalived-demo-client ip route replace default via 10.217.10.100
docker exec keepalived-demo-target ip route replace default via 10.217.20.100
docker exec keepalived-demo-a keepalived
sleep 5
docker exec keepalived-demo-b keepalived
sleep 2
docker exec keepalived-demo-a ip -4 addr show | grep secondary
docker exec keepalived-demo-b timeout 6 tcpdump -ln -i eth0 -c 2 proto 112
docker exec keepalived-demo-client ping -c 3 10.217.20.60
docker exec keepalived-demo-client ping -c 23 10.217.20.60 &
test_pid=$!
sleep 12
docker exec keepalived-demo-a ip link set eth0 down
wait "$test_pid"
docker exec keepalived-demo-b ip -4 addr show | grep secondary
docker exec keepalived-demo-client ping -c 3 10.217.20.60
docker exec keepalived-demo-a ip link set eth0 up
sleep 7
docker exec keepalived-demo-a ip -4 addr show | grep secondary
docker exec keepalived-demo-client ping -c 3 10.217.20.60
docker exec keepalived-demo-a ip link set eth1 down
sleep 6
docker exec keepalived-demo-b ip -4 addr show | grep secondary
docker exec keepalived-demo-client ping -c 3 10.217.20.60
docker exec keepalived-demo-a ip link set eth1 up
sleep 7
docker exec keepalived-demo-client ping -c 3 10.217.20.60
