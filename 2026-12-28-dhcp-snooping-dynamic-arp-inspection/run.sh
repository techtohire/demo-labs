#!/bin/sh
set -eu
cd "$(dirname "$0")"
if docker container inspect dhcpdai-demo-switch >/dev/null 2>&1 || docker network inspect dhcpdai-demo-net >/dev/null 2>&1; then
 echo "Lab name already in use. Check your existing lab first."
 exit 1
fi
trap 'sh cleanup.sh' EXIT
trap 'exit 1' INT TERM
sh start.sh
check() {
 printf '\n$ %s\n' "$1"
 docker exec dhcpdai-demo-switch sh -c "$1"
}
check 'apk add --no-cache iproute2 dnsmasq tcpdump'
check 'sh links.sh'
check 'ip -n server -br -4 addr show'
check 'sed -n '"'"'3,6p'"'"' guard.sh'
check 'sh guard.sh'
check 'tc filter show dev p2 ingress | grep -E '"'"'handle|src_port|action order'"'"''
check 'tc filter show dev p1 ingress | wc -l'
check 'sh serve.sh server | grep '"'"'DHCP, IP range'"'"''
check 'sh lease.sh'
sleep 1
check 'grep -E '"'"'DHCP(DISCOVER|OFFER|REQUEST|ACK)'"'"' /tmp/server.log | cut -d '"'"']'"'"' -f2'
check 'cat /tmp/record'
check 'tc filter show dev p2 ingress pref 20 | grep -E '"'"'src_mac|arp_sip|arp_sha|action order'"'"''
check 'ip netns exec client ping -c 2 -W 1 10.77.0.1'
check 'sh serve.sh test | grep '"'"'DHCP, IP range'"'"''
check 'tc -s filter show dev p3 ingress pref 10 | grep -E '"'"'action order|Sent '"'"''
check 'sh lease.sh'
sleep 1
check 'grep DHCPOFFER /tmp/test.log | cut -d '"'"']'"'"' -f2'
check 'tc -s filter show dev p3 ingress pref 10 | grep -E '"'"'action order|Sent '"'"''
check 'kill "$(cat /tmp/test.pid)" && echo "Stop request sent to the Test service"'
check 'tc -s filter show dev p3 ingress pref 30 | grep -E '"'"'action order|Sent '"'"''
check 'ip -n test addr add 10.77.0.20/24 dev lan'
check 'ip -n server neigh flush dev lan'
check 'ip netns exec test tcpdump -t -nn -l -i lan -c 2 arp host 10.77.0.20 >/tmp/claims 2>/tmp/listen &'
sleep 1
check 'ip netns exec server ping -c 1 -W 1 10.77.0.20'
sleep 1
check 'cat /tmp/claims'
check 'tc -s filter show dev p3 ingress pref 30 | grep -E '"'"'action order|Sent '"'"''
check 'tc -s filter show dev p2 ingress pref 20 | grep -E '"'"'action order|Sent '"'"''
check 'ip -n server neigh show dev lan'
check 'tc filter del dev p2 ingress protocol arp pref 20'
check 'ip -n client neigh flush dev lan'
if check 'ip netns exec client ping -c 1 -W 1 10.77.0.1'; then echo "Unexpected reply"; exit 1; fi
sleep 3
check 'tc -s filter show dev p2 ingress pref 30 | grep -E '"'"'action order|Sent '"'"''
check 'sh lease.sh'
sleep 1
check 'ip netns exec client ping -c 1 -W 1 10.77.0.1'
check 'cat rollout.txt'
