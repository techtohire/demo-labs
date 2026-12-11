#!/usr/bin/env bash
# start the lab Flask app ($1 = vuln | fixed) on 127.0.0.1:5050 in the background
L=$1; cd "$HOME/openant-lab"; mkdir -p out
NETOPS_DB_PATH="$PWD/out/netops_$L.db" DEVICES_JSON="$PWD/testdata/devices.json" PORT=5050 \
  setsid nohup ./venv/bin/python lab/app_$L/app.py > out/flask_$L.log 2>&1 < /dev/null &
echo $! > out/app_$L.pid
for i in $(seq 1 30); do curl -sf "http://127.0.0.1:5050/api/status?name=core-rtr-01.lab.test" >/dev/null && break; sleep 0.5; done
echo "app_$L listening:"; ss -ltn | grep ':5050 '
