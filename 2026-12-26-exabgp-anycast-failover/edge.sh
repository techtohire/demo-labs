set -eu
touch /etc/frr/vtysh.conf
sed -i 's/^bgpd=no/bgpd=yes/' /etc/frr/daemons
cat /lab/edge.conf >/etc/frr/frr.conf
exec /usr/lib/frr/docker-start
