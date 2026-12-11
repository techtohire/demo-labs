#!/usr/bin/env bash
# stop the lab MCP servers started by start_servers.sh / restart_fixed.sh; files are left in place
cd "$HOME/mcpscan-lab"; for f in out/clean.pid out/fixed.pid; do [ -f $f ] && kill "$(cat $f)" 2>/dev/null; done; sleep 1
ss -ltn | grep -E ':(8001|8002) ' || echo "lab MCP servers stopped"
