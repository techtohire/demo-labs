#!/usr/bin/env bash
# start the clean (8001) and poisoned (8002) lab MCP servers on 127.0.0.1 in the background (pid files in out/)
cd "$HOME/mcpscan-lab"; mkdir -p out
setsid nohup .venv/bin/python servers/clean_netops_server.py --port 8001 > out/server_clean.log 2>&1 < /dev/null & echo $! > out/clean.pid
setsid nohup .venv/bin/python servers/poisoned_netops_server.py --port 8002 > out/server_poisoned.log 2>&1 < /dev/null & echo $! > out/poisoned.pid
for i in $(seq 1 30); do ss -ltn | grep -q ':8002 ' && ss -ltn | grep -q ':8001 ' && break; sleep 0.5; done
ss -ltn | grep -E ':(8001|8002) '
