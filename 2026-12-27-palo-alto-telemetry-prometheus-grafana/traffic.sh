#!/bin/sh
set -eu
server=10.74.30.10
case "${1:-}" in
  tcp) iperf3 -c "$server" -t 60 -i 5 -b 5M ;;
  reverse) iperf3 -c "$server" -t 60 -i 5 -R -b 5M ;;
  udp) iperf3 -c "$server" -u -b 2M -t 60 -i 5 ;;
  ping) ping -i 0.2 -c 250 "$server" ;;
  public) curl -fSL --max-time 45 -o /dev/null https://www.rfc-editor.org/rfc/rfc9110.txt ;;
  http) curl --fail --limit-rate 160K -o /dev/null "http://$server/sample.bin" ;;
  *) echo "Usage: sh traffic.sh tcp|reverse|udp|ping|public|http" >&2; exit 2 ;;
esac
