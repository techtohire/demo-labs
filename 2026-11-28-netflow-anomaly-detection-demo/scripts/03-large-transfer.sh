#!/usr/bin/env bash
# Pattern 3: Unusual large outbound transfer from lab-client (192.0.2.10) to lab-fileserver (10.198.51.20:8000)
set -euo pipefail
SIZE_MB="${1:-60}"
echo "[pattern-3] Uploading ${SIZE_MB} MB single-flow outbound payload to 10.198.51.20:8000/upload..."
dd if=/dev/zero bs=1M count="${SIZE_MB}" status=none | \
  curl -sS -X POST -H "Content-Type: application/octet-stream" \
       --data-binary @- http://10.198.51.20:8000/upload
echo "[pattern-3] Large outbound transfer complete."
