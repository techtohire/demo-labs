#!/bin/sh
set -eu
for port in p2 p3; do
 tc filter add dev "$port" ingress protocol ip pref 10 flower ip_proto udp src_port 67 action drop
 tc filter add dev "$port" ingress protocol arp pref 30 flower action drop
done
python -u watch.py >/tmp/record 2>&1 &
echo $! >/tmp/watcher
echo "Watching server replies on p1"
sleep 1
