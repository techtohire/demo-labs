#!/usr/bin/env bash
# Load qwen3:8b into memory once (same num_ctx as the audit, so Ollama does not reload it).
curl -fsS http://127.0.0.1:11434/api/generate \
  -d '{"model":"qwen3:8b","prompt":"Reply with OK.","think":false,"stream":false,"keep_alive":"30m","options":{"num_ctx":4096,"temperature":0}}' \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); print("reply:", d["response"].strip(), "| load:", round(d["load_duration"]/1e9,1), "s | total:", round(d["total_duration"]/1e9,1), "s")'
