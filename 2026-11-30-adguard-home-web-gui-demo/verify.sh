#!/usr/bin/env bash
set -euo pipefail

echo "=== AdGuard Home Official Binary & Version ==="
/opt/AdGuardHome/AdGuardHome --version

echo ""
echo "=== Service Status ==="
sudo /opt/AdGuardHome/AdGuardHome -s status

echo ""
echo "=== Loopback-Only Listener Check (expect 127.0.0.1 only, zero 0.0.0.0/*) ==="
sudo ss -tulnp | grep -E 'AdGuard|8080|:53 '

NON_LOOPBACK=$(sudo ss -tulnp | grep AdGuardHome | grep -v '127\.0\.0\.1:' || true)
if [ -n "$NON_LOOPBACK" ]; then
  echo "FAIL: Non-loopback AdGuardHome listener detected:"
  echo "$NON_LOOPBACK"
  exit 1
else
  echo "PASS: All AdGuardHome listeners are bound strictly to 127.0.0.1."
fi

echo ""
echo "=== Live Loopback DNS Checks ==="
echo -n "example.com -> "
dig @127.0.0.1 example.com A +short | tr '\n' ' '; echo ""
echo -n "app.lab.internal (rewrite) -> "
dig @127.0.0.1 app.lab.internal A +short
echo -n "blocked-demo.example (custom rule) -> "
dig @127.0.0.1 blocked-demo.example A +short
