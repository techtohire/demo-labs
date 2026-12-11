#!/usr/bin/env bash
set -euo pipefail

/scripts/generate-certs.sh

echo "[lab] Starting OpenSSL TLS 1.3 s_server on 198.51.100.10:4433 (server.tls.lab)..."
exec openssl s_server \
  -accept 198.51.100.10:4433 \
  -cert /certs/server.crt \
  -key /certs/server.key \
  -cert_chain /certs/ca.crt \
  -tls1_3 \
  -www
