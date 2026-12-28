set -eu
for host in server test; do
 last=40
 if [ "$host" = test ]; then last=90; fi
 ip netns exec "$host" dnsmasq --conf-file=/dev/null --port=0 --interface=lan --bind-interfaces --no-ping --user=root --dhcp-range=192.0.2.$last,192.0.2.$last,1h --dhcp-leasefile=/run/$host.leases --pid-file=/run/$host.pid --log-facility=/run/$host.log --log-dhcp
 grep 'DHCP, IP range' /run/$host.log
done
