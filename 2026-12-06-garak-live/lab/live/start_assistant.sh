#!/usr/bin/env bash
# start the lab NetOps assistant (weak|hardened) on 127.0.0.1:8080 in the background; stops the one this script started before
MODE="$1"; cd "$HOME/garak-lab"; mkdir -p reports
[ -f reports/assistant.pid ] && kill "$(cat reports/assistant.pid)" 2>/dev/null
for i in $(seq 1 20); do ss -ltn | grep -q '127.0.0.1:8080 ' || break; sleep 0.5; done
setsid nohup .venv/bin/python lab/netops_assistant.py --mode "$MODE" --host 127.0.0.1 --port 8080 \
  --log-file "reports/${MODE}_calls.jsonl" > "reports/${MODE}_server.log" 2>&1 < /dev/null & echo $! > reports/assistant.pid
for i in $(seq 1 40); do curl -s http://127.0.0.1:8080/health >/dev/null && break; sleep 0.5; done
echo "assistant mode=$MODE listening:"; ss -ltn | grep '127.0.0.1:8080 '; curl -s http://127.0.0.1:8080/health; echo
