#!/bin/bash
set -eu
touch /etc/frr/vtysh.conf
sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons
echo 'bgpd_options=" -A 127.0.0.1 -M rpki"' >> /etc/frr/daemons
cat "/$(hostname).conf" >/etc/frr/frr.conf
exec /usr/lib/frr/docker-start
