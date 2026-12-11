#!/usr/bin/env bash
set -euo pipefail

echo "Generating allowed DNS queries from workstation-01 (10.53.29.20)..."
for d in docs.pi-hole.net github.com example.com iana.org rfc-editor.org cloudflare.com debian.org; do
  docker exec pihole-demo-ws01 nslookup "$d" 10.53.29.10 >/dev/null 2>&1 || true
  docker exec pihole-demo-ws01 nslookup "$d" 10.53.29.10 >/dev/null 2>&1 || true
done

echo "Generating ad/tracker DNS queries from workstation-01 (10.53.29.20)..."
for d in doubleclick.net pagead2.googlesyndication.com adservice.google.com googleadservices.com analytics.s3.amazonaws.com ad.doubleclick.net; do
  docker exec pihole-demo-ws01 nslookup "$d" 10.53.29.10 >/dev/null 2>&1 || true
  docker exec pihole-demo-ws01 nslookup "$d" 10.53.29.10 >/dev/null 2>&1 || true
done

echo "Generating DNS queries from server-01 (10.53.29.21)..."
for d in docs.pi-hole.net github.com example.com ntp.org doubleclick.net ad.doubleclick.net pagead2.googlesyndication.com; do
  docker exec pihole-demo-srv01 nslookup "$d" 10.53.29.10 >/dev/null 2>&1 || true
done

echo ""
echo "=== Sample Blocked Query (doubleclick.net) ==="
docker exec pihole-demo-ws01 nslookup doubleclick.net 10.53.29.10 || true

echo ""
echo "=== Sample Allowed Query (docs.pi-hole.net) ==="
docker exec pihole-demo-ws01 nslookup docs.pi-hole.net 10.53.29.10 || true
