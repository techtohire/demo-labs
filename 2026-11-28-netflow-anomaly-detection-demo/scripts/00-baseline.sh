#!/usr/bin/env bash
# Pattern 0: Normal baseline HTTP traffic between lab-client (192.0.2.10) and lab-web (10.198.51.10)
set -euo pipefail
ROUNDS="${1:-20}"
echo "[baseline] Sending ${ROUNDS} normal HTTP GET requests to 10.198.51.10:80..."
for i in $(seq 1 "${ROUNDS}"); do
  curl -sS -o /dev/null -w "req ${i}: HTTP %{http_code} %{size_download}B\n" http://10.198.51.10/
  sleep 1
done
echo "[baseline] Complete."
