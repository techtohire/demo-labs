#!/usr/bin/env bash
# stop the lab Flask app started by start_app.sh ($1 = vuln | fixed); files are left in place
cd "$HOME/openant-lab"; kill "$(cat out/app_$1.pid)" 2>/dev/null; sleep 1
ss -ltn | grep -q ':5050 ' && echo "still listening" || echo "app_$1 stopped"
