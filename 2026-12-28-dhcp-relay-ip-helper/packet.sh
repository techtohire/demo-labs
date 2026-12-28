#!/bin/sh
set -eu
tcpdump -nn -vv -K -r /run/after.pcap 2>/run/decode.log |
awk -v want="$1" '
/^[0-9]/ { n++ }
n != want { next }
/^[0-9]/ { print $1, $2, $3; next }
/BOOTP/ {
  print $1, $2, $3
  sub(/^.*length [0-9]+, /, "")
  print
}
/Your-IP|Gateway-IP|Client-Ethernet|DHCP-Message|Server-ID|Requested-IP|Lease-Time|Subnet-Mask .*length|Default-Gateway .*length|Client-ID/ {
  sub(/^[ \t]+/, "")
  print
}'
