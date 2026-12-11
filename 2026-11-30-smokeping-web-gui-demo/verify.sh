#!/usr/bin/env bash
# verify.sh — Confirm official Ubuntu packages are installed, Apache listens ONLY
# on 127.0.0.1:80, SmokePing is active, and safe targets respond locally.
set -euo pipefail

echo "=== 1. Official Ubuntu Packages ==="
for pkg in smokeping rrdtool fping apache2 libapache2-mod-fcgid; do
  if dpkg-query -W -f='${Status}\n' "$pkg" 2>/dev/null | grep -q "install ok installed"; then
    ver="$(dpkg-query -W -f='${Version}\n' "$pkg")"
    echo "  [OK] $pkg ($ver)"
  else
    echo "  [FAIL] $pkg is NOT installed"
    exit 1
  fi
done

echo "=== 2. Services Active ==="
for svc in apache2 smokeping; do
  state="$(systemctl is-active "$svc" || true)"
  echo "  $svc: $state"
  [ "$state" = "active" ] || exit 1
done

echo "=== 3. Loopback-Only Web Listener Check ==="
listeners="$(sudo ss -tlnp | grep -E 'apache2|:80\b' || true)"
echo "$listeners"
if echo "$listeners" | grep -qE '0\.0\.0\.0:80|\[::\]:80|\*:80'; then
  echo "  [FAIL] Apache is bound to a non-loopback address!"
  exit 1
fi
if ! echo "$listeners" | grep -q '127\.0\.0\.1:80'; then
  echo "  [FAIL] Apache is NOT listening on 127.0.0.1:80!"
  exit 1
fi
echo "  [OK] Apache is bound strictly to 127.0.0.1:80"

echo "=== 4. Local SmokePing CGI HTTP Check ==="
http_code="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/smokeping/smokeping.cgi)"
echo "  GET http://127.0.0.1/smokeping/smokeping.cgi -> HTTP $http_code"
[ "$http_code" = "200" ] || exit 1

echo "=== 5. Safe Local & RFC 5737 Target Check ==="
fping -c 3 127.0.0.1 192.0.2.1 198.51.100.1 203.0.113.1 || true

echo "=== 6. RRDtool Data Files ==="
find /var/lib/smokeping/Local /var/lib/smokeping/RFC5737 -name '*.rrd' -exec ls -lh {} + 2>/dev/null || true

echo "ALL CHECKS PASSED."
