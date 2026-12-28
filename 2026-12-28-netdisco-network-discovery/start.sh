set -eu
ip link add br0 type bridge
ip link set br0 up
ip link add swp2 type dummy
ip link set swp2 master br0
ip link set swp2 up
ip addr add "$LINK_ADDRESS" dev br0
mkdir -p /var/agentx /run/lldpd
umask 077
sed "s/READ_KEY/$READ_KEY/" /snmp.in >/run/switch.conf
snmpd -C -c /run/switch.conf -Lf /dev/null
until ip link show swp1 >/dev/null 2>&1; do sleep 1; done
ip link set swp1 master br0
ip link set swp1 up
umask 022
exec lldpd -d -x -I swp1 -m eth0 -H 15
