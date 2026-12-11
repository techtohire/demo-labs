#!/bin/sh
set -eu

# Create and bring up dummy0 loopback interface so the device exposes
# at least two non-loopback interfaces (eth0 and dummy0) plus lo.
if ! ip link show dummy0 >/dev/null 2>&1; then
    ip link add dummy0 type dummy
fi
ip addr replace 10.255.0.1/32 dev dummy0
ip link set dummy0 up

# Ensure FRR config permissions are valid before starting daemons.
chown -R frr:frr /etc/frr
chmod 640 /etc/frr/frr.conf /etc/frr/daemons

# Start FRR daemons (zebra, staticd, mgmtd) and apply /etc/frr/frr.conf.
/usr/lib/frr/frrinit.sh start

# Run snmpd in the foreground on udp:161 (use -C so /etc/snmp/snmpd.conf is read once).
exec /usr/sbin/snmpd -f -Le -C -c /etc/snmp/snmpd.conf
