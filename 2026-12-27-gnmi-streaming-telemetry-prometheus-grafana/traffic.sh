#!/bin/sh
set -eu
exec </dev/null
dst=10.73.3.10
case "$1" in
 tcp) docker compose exec -T sender iperf3 -c "$dst" -b 40M -t "${2:-60}" ;;
 udp) docker compose exec -T sender iperf3 -c "$dst" -u -b 18M -t "${2:-24}" ;;
 http)
   for i in 1 2 3; do
     docker compose exec -T http curl -fsS --max-time 10 --limit-rate 3M \
       -o /dev/null -w 'Downloaded %{size_download} bytes at %{speed_download} B/s\n' \
       "http://$dst/data"
     sleep 4
   done ;;
 ping) docker compose exec -T client ping -q -i 0.001 -w "${2:-25}" "$dst" ;;
 *) echo "Use tcp, udp, http or ping"; exit 1 ;;
esac

