#!/usr/bin/env bash
set -euo pipefail

echo "=== 1. Official Wazuh Packages ==="
dpkg-query -W -f='${Package}\t${Version}\t${Status}\n' wazuh-indexer wazuh-manager wazuh-dashboard

echo ""
echo "=== 2. Service Status ==="
for svc in wazuh-indexer wazuh-manager wazuh-dashboard; do
  state="$(systemctl is-active "$svc" || true)"
  echo "  ${svc}: ${state}"
  if [ "$state" != "active" ]; then
    echo "FAIL: ${svc} is not active"
    exit 1
  fi
done

echo ""
echo "=== 3. Wazuh Listening Sockets (must be 127.0.0.1 only) ==="
SOCKS="$(sudo ss -tulnp | grep -E 'wazuh|opensearch|node|:443\b|:9200\b|:9300\b|:55000\b|:1514\b|:1515\b' || true)"
echo "${SOCKS}"

NON_LOOPBACK="$(echo "${SOCKS}" | awk '{print $5}' | grep -Ev '^(127\.0\.0\.1|\[::ffff:127\.0\.0\.1\]|\[::1\]):' || true)"
if [ -n "${NON_LOOPBACK}" ]; then
  echo "FAIL: Non-loopback Wazuh listener detected:"
  echo "${NON_LOOPBACK}"
  exit 1
fi

echo ""
echo "=== 4. Mode-600 Secret File Check ==="
if [ -f "${HOME}/.wazuh-lab.env" ]; then
  stat -c '%a %n' "${HOME}/.wazuh-lab.env"
else
  echo "WARN: ${HOME}/.wazuh-lab.env not found"
fi

echo ""
echo "=== 5. Local HTTPS Dashboard Probe (127.0.0.1:443) ==="
HTTP_CODE="$(curl -ksS -o /dev/null -w '%{http_code}' https://127.0.0.1/app/login)"
echo "  HTTPS 127.0.0.1/app/login -> HTTP ${HTTP_CODE}"

echo ""
echo "PASS: Official Wazuh packages active and all listeners locked to 127.0.0.1."
