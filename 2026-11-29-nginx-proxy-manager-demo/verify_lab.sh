#!/usr/bin/env bash
set -euo pipefail

NPM_DEMO_USER="${NPM_DEMO_USER:-netops}"
NPM_DEMO_PASS="${NPM_DEMO_PASS:-}"

echo "=== 1. Stack & Loopback Bindings ==="
docker compose ps --format "table {{.Name}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"
ss -tln | grep -E ":(80|81|443|8088|9001|9002|9003) " || true
curl -s http://127.0.0.1:81/api/
echo ""

echo "=== 2. Proxy Host & Force SSL (app1.lab.internal) ==="
curl -sI -H "Host: app1.lab.internal" http://127.0.0.1:80/ | tr -d '\r' | head -n 8
curl -skI --resolve app1.lab.internal:443:127.0.0.1 https://app1.lab.internal/ | tr -d '\r' | head -n 6
echo | openssl s_client -servername app1.lab.internal -connect 127.0.0.1:443 2>/dev/null \
  | openssl x509 -noout -subject -dates -ext subjectAltName

echo "=== 3. Access List (app2.lab.internal) ==="
curl -skI --resolve app2.lab.internal:443:127.0.0.1 https://app2.lab.internal/ | tr -d '\r' | head -n 5
if [ -n "$NPM_DEMO_PASS" ]; then
  curl -sk -u "${NPM_DEMO_USER}:${NPM_DEMO_PASS}" -i --resolve app2.lab.internal:443:127.0.0.1 https://app2.lab.internal/ \
    | tr -d '\r' | grep -E "HTTP/|<h1>|<title>"
else
  echo "(Set NPM_DEMO_PASS to test authenticated HTTP 200 response)"
fi

echo "=== 4. Custom Location (app1.lab.internal / vs /api/) ==="
curl -sk --resolve app1.lab.internal:443:127.0.0.1 https://app1.lab.internal/ | grep -o "<h1>.*</h1>"
curl -sk --resolve app1.lab.internal:443:127.0.0.1 https://app1.lab.internal/api/
echo ""

echo "=== 5. TCP Stream (:8088) & Redirection Host (old.lab.internal) ==="
curl -s http://127.0.0.1:8088/
echo ""
curl -sI -H "Host: old.lab.internal" http://127.0.0.1:80/docs | tr -d '\r' | head -n 8
