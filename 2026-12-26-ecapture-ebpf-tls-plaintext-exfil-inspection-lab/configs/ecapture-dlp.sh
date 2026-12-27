#!/bin/sh
# Reference gojue/ecapture v2.12.2 eBPF OpenSSL 3.0 uprobe TLS inspection command
set -eu
/usr/local/bin/ecapture tls \
  --model text \
  --text-source hook \
  --libssl /usr/lib/x86_64-linux-gnu/libssl.so.3 \
  --output /var/log/ecapture-tls.log
