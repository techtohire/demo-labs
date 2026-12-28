#!/bin/sh
set -eu
tcpdump -pni any -U -w /run/$1.pcap 'udp port 67 or 68' </dev/null >/run/$1.log 2>&1 &
echo $! > /run/$1.pid
sleep 1
cat /run/$1.log
