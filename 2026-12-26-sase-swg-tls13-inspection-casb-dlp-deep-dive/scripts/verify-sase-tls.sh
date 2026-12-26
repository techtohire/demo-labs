#!/usr/bin/env bash
# 4-Layer SASE SWG TLS 1.3 Inspection, Bypass & CASB Verification Playbook
set -euo pipefail

TEST_SITE="${TEST_SITE:-www.example.com}"
PINNED_SITE="${PINNED_SITE:-api.github.com}"

echo "=== Layer 1: Verify Nearest Anycast SASE PoP Latency & Egress IP ==="
curl -s -o /dev/null -w "connect=%{time_connect}s tls=%{time_appconnect}s total=%{time_total}s\n" "https://${TEST_SITE}" || true

echo "=== Layer 2: Confirm SASE Intermediate CA Chain on Inspected HTTPS Site ==="
openssl s_client -connect "${TEST_SITE}:443" -servername "${TEST_SITE}" -tls1_3 </dev/null 2>/dev/null \
  | openssl x509 -noout -issuer -subject -dates || true

echo "=== Layer 3: Confirm Pinned Developer Site (${PINNED_SITE}) Bypasses TLS Decryption ==="
openssl s_client -connect "${PINNED_SITE}:443" -servername "${PINNED_SITE}" -tls1_3 </dev/null 2>/dev/null \
  | openssl x509 -noout -issuer -subject || true

echo "=== Layer 4: Run Offline SASE Policy, CASB Tenant & Inline DLP Self-Test ==="
python3 "$(dirname "$0")/dlp_scanner.py" --self-test
