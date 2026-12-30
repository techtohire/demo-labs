#!/bin/sh
# Run as root inside the corresponding Alpine end host, not on the build host.
set -eu
role=${1:?Usage: sh host-setup.sh CLIENT|WEB|ATTACKER|REMOTE}
case "$role" in
 CLIENT) addr=10.10.10.11; gateway=10.10.10.1;;
 WEB) addr=10.10.10.20; gateway=10.10.10.1;;
 ATTACKER) addr=10.10.10.66; gateway=10.10.10.1;;
 REMOTE) addr=10.20.20.40; gateway=10.20.20.1;;
 *) exit 1;;
esac
hostname "$role"
ip addr add "$addr/24" dev eth0
ip link set eth0 up
ip route add default via "$gateway"
# Optional read-only ISO contains extracted curl libraries and busybox-extras.
# The build host downloads this tooling; the lab has no external connection.
mkdir -p /mnt/tools /opt/tools
mount /dev/sr0 /mnt/tools
cp -a /mnt/tools/. /opt/tools/
export PATH=/opt/tools/usr/bin:$PATH
export LD_LIBRARY_PATH=/opt/tools/usr/lib
if [ "$role" = WEB ]; then
 mkdir -p /www
 echo 'VACL lab: WEB is reachable' > /www/index.html
 busybox-extras httpd -p 80 -h /www
 tcpsvd 0.0.0.0 5001 cat > /tmp/tcp.log 2>&1 &
fi
printf '%s\n' 'For later shells: export PATH=/opt/tools/usr/bin:$PATH' 'export LD_LIBRARY_PATH=/opt/tools/usr/lib'
