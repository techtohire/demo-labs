#!/bin/sh
# Run only inside the DMZ GNS3 end-host node.
mkdir -p /srv/web
printf '%s\n' 'DMZ web service: authorized ZBF lab' > /srv/web/index.html
hostname dmz
ip link set eth0 up
ip addr replace 10.20.20.20/24 dev eth0
ip route replace default via 10.20.20.1
printf 'nameserver 192.168.122.1\n' > /etc/resolv.conf
python3 -m http.server 80 --bind 10.20.20.20 --directory /srv/web >/tmp/http.log 2>&1 &
dnsmasq --no-resolv --no-hosts --bind-interfaces --listen-address=10.20.20.20 --address=/web.lab/10.20.20.20 --pid-file=/tmp/dnsmasq.pid
iperf3 -s -D
