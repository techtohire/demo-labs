#!/bin/sh
# Run only inside the isolated source host. All bursts have hard deadlines.
set -eu
ROUTER_TEST_IP=${ROUTER_TEST_IP:-10.10.10.1}
RECEIVER_TEST_IP=${RECEIVER_TEST_IP:-10.20.20.2}
ping -c 3 -W 2 "$ROUTER_TEST_IP"
ping -c 3 -W 2 "$RECEIVER_TEST_IP"
# The following router-directed burst is expected to lose replies under CoPP.
ping -q -c 1000 -i 0.01 -s 200 -w 15 "$ROUTER_TEST_IP" || true
ping -q -c 1000 -i 0.01 -s 200 -w 15 "$RECEIVER_TEST_IP"
ping -q -i 0.01 -s 200 -w 35 "$ROUTER_TEST_IP" > /tmp/copp-control-test.txt &
traffic_pid=$!
trap 'kill "$traffic_pid" 2>/dev/null || true' EXIT HUP INT TERM
ping -q -c 1000 -i 0.01 -s 200 -w 15 "$RECEIVER_TEST_IP"
wait "$traffic_pid" || true
cat /tmp/copp-control-test.txt
