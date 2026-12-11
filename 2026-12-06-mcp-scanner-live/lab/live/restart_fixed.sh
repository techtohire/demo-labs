#!/usr/bin/env bash
# stop the poisoned server on 8002 and start the same server with --fixed (clean tool description) on 8002
cd "$HOME/mcpscan-lab"; kill "$(cat out/poisoned.pid)" 2>/dev/null
for i in $(seq 1 20); do ss -ltn | grep -q ':8002 ' || break; sleep 0.5; done
setsid nohup .venv/bin/python servers/poisoned_netops_server.py --port 8002 --fixed > out/server_fixed.log 2>&1 < /dev/null & echo $! > out/fixed.pid
for i in $(seq 1 30); do ss -ltn | grep -q ':8002 ' && break; sleep 0.5; done
echo "8002 now serves the fixed tool description:"; ss -ltn | grep ':8002 '
