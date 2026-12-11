#!/usr/bin/env bash
set -euo pipefail

# Technitium DNS Server lab verification script
# Requires TECHNITIUM_ADMIN_PASS to be set in the environment (never hardcode passwords).

BASE_URL="${TECHNITIUM_URL:-http://127.0.0.1:5380}"
ADMIN_USER="${TECHNITIUM_ADMIN_USER:-admin}"

if [[ -z "${TECHNITIUM_ADMIN_PASS:-}" ]]; then
  echo "ERROR: Set TECHNITIUM_ADMIN_PASS in your environment before running verify.sh." >&2
  exit 1
fi

echo "=== 1. Container & Loopback Binding Check ==="
docker ps --filter "name=dns-server" --format "table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"

echo ""
echo "=== 2. Health Check Endpoint (inside container loopback) ==="
docker exec dns-server curl -fsS "http://127.0.0.1:5380/api/dnsClient/healthCheck" | jq .

echo ""
echo "=== 3. API Login & Version Check ==="
TOKEN=$(curl -fsS --get \
  --data-urlencode "user=${ADMIN_USER}" \
  --data-urlencode "pass=${TECHNITIUM_ADMIN_PASS}" \
  --data-urlencode "includeInfo=true" \
  "${BASE_URL}/api/user/login" | jq -r '.token // empty')

if [[ -z "${TOKEN}" ]]; then
  echo "ERROR: Login failed. Check TECHNITIUM_ADMIN_PASS." >&2
  exit 1
fi
echo "Authenticated as ${ADMIN_USER} (token received, redacted)."

curl -fsS "${BASE_URL}/api/settings/get?token=${TOKEN}" | jq '{version: .response.version, dnsServerDomain: .response.dnsServerDomain, recursion: .response.recursion, enableLogging: .response.enableLogging, dnssecValidation: .response.dnssecValidation}'

echo ""
echo "=== 4. Authoritative Zone & Records Check (lab.internal) ==="
curl -fsS "${BASE_URL}/api/zones/list?token=${TOKEN}" | jq '[.response.zones[] | {name, type, disabled}]'

echo ""
echo "=== 5. Live DNS Resolution via 127.0.0.1:53 ==="
echo "--- A record: app.lab.internal ---"
dig +noall +answer +stats @127.0.0.1 app.lab.internal A
echo "--- CNAME record: www.lab.internal ---"
dig +noall +answer @127.0.0.1 www.lab.internal A
echo "--- TXT record: lab.internal ---"
dig +noall +answer @127.0.0.1 lab.internal TXT
echo "--- Recursive lookup: technitium.com ---"
dig +noall +answer +stats @127.0.0.1 technitium.com A

echo ""
echo "=== 6. Logout Session ==="
curl -fsS "${BASE_URL}/api/user/logout?token=${TOKEN}" | jq '{status}'
echo "All verification checks passed."
