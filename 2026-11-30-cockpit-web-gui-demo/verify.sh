#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Official Ubuntu Cockpit Packages ==="
for pkg in cockpit cockpit-ws cockpit-bridge cockpit-system cockpit-networkmanager; do
  if dpkg-query -W -f='${Status}\t${Package}\t${Version}\n' "$pkg" 2>/dev/null | grep -q "install ok installed"; then
    dpkg-query -W -f='  [OK] ${Package} ${Version}\n' "$pkg"
  else
    echo "  [FAIL] Package not installed: $pkg"
    exit 1
  fi
done

echo ""
echo "=== 2. Official systemd Drop-In (/etc/systemd/system/cockpit.socket.d/listen.conf) ==="
DROPIN="/etc/systemd/system/cockpit.socket.d/listen.conf"
if [[ ! -f "$DROPIN" ]]; then
  echo "  [FAIL] Drop-in missing: $DROPIN"
  exit 1
fi
cat "$DROPIN"

echo ""
echo "=== 3. Active Socket Listener Verification (ss -tlnp) ==="
LISTEN_OUT="$(sudo ss -tlnp | grep ':9090' || true)"
echo "$LISTEN_OUT"

if [[ -z "$LISTEN_OUT" ]]; then
  echo "  [FAIL] Nothing is listening on TCP port 9090."
  exit 1
fi

if echo "$LISTEN_OUT" | grep -Eq '(0\.0\.0\.0:9090|\*:9090|\[::\]:9090)'; then
  echo "  [FAIL] Wildcard listener detected on port 9090! Expected loopback-only 127.0.0.1:9090."
  exit 1
fi

if ! echo "$LISTEN_OUT" | grep -q '127\.0\.0\.1:9090'; then
  echo "  [FAIL] Expected 127.0.0.1:9090 listener not found."
  exit 1
fi

echo "  [OK] Verified: cockpit.socket is bound exclusively to 127.0.0.1:9090."

echo ""
echo "=== 4. Local HTTPS TLS Endpoint Check ==="
HTTP_CODE="$(curl -ksS -o /dev/null -w '%{http_code}' https://127.0.0.1:9090/)"
echo "  HTTPS GET https://127.0.0.1:9090/ -> HTTP ${HTTP_CODE}"
if [[ "$HTTP_CODE" != "200" ]]; then
  echo "  [FAIL] Unexpected HTTP status code: ${HTTP_CODE}"
  exit 1
fi
echo "  [OK] Cockpit TLS endpoint responded with HTTP 200 on loopback."
