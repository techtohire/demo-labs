#!/usr/bin/env bash
# start the thinking-off Ollama proxy (127.0.0.1:11435 -> 127.0.0.1:11434) in the background; logs every call to out/model_timings.jsonl
cd "$HOME/openant-lab"; mkdir -p out
OUT_DIR="$PWD/out" setsid nohup ./venv/bin/python lab/ollama_proxy.py > out/ollama_proxy.log 2>&1 < /dev/null &
echo $! > out/proxy.pid
for i in $(seq 1 30); do curl -sf http://127.0.0.1:11435/health >/dev/null && break; sleep 0.5; done
echo "proxy health: $(curl -s http://127.0.0.1:11435/health)"
