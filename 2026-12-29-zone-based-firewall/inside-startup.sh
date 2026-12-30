#!/bin/sh
# Run only inside the INSIDE GNS3 end-host node.
mkdir -p /srv/web
printf '%s\n' 'Inside service: protected by ZBF' > /srv/web/index.html
hostname inside
ip link set eth0 up
ip addr replace 10.10.10.10/24 dev eth0
ip route replace default via 10.10.10.1
printf 'nameserver 192.168.122.1\n' > /etc/resolv.conf
python3 -m http.server 80 --bind 10.10.10.10 --directory /srv/web >/tmp/http.log 2>&1 &
