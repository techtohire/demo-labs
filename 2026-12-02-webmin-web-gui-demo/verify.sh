#!/usr/bin/env bash
set -euo pipefail

# Verify Webmin is active, bound strictly to 127.0.0.1:10000, and has zero wildcard listeners.

WEBMIN_BIND_IP="${WEBMIN_BIND_IP:-127.0.0.1}"
WEBMIN_PORT="${WEBMIN_PORT:-10000}"

echo "=== 1. Webmin Package & Service ==="
dpkg-query -W -f='Package: ${Package} ${Version}\n' webmin
SERVICE_STATE="$(systemctl is-active webmin)"
echo "Service webmin: ${SERVICE_STATE}"
if [ "${SERVICE_STATE}" != "active" ]; then
  echo "FAIL: webmin service is not active" >&2
  exit 1
fi

echo ""
echo "=== 2. Socket Listener Audit (Port ${WEBMIN_PORT}) ==="
SOCKETS="$(sudo ss -tulnp | grep ":${WEBMIN_PORT} " || true)"
echo "${SOCKETS}"

if ! echo "${SOCKETS}" | grep -q "${WEBMIN_BIND_IP}:${WEBMIN_PORT}"; then
  echo "FAIL: expected listener on ${WEBMIN_BIND_IP}:${WEBMIN_PORT} not found" >&2
  exit 1
fi

if echo "${SOCKETS}" | grep -Eq '(0\.0\.0\.0|\*|\[::\]):'"${WEBMIN_PORT}"; then
  echo "FAIL: wildcard listener detected on port ${WEBMIN_PORT}" >&2
  exit 1
fi
echo "PASS: loopback listener confirmed and no wildcard listener on port ${WEBMIN_PORT}."

echo ""
echo "=== 3. Loopback HTTPS Probe ==="
HTTP_CODE="$(curl -k -s -o /dev/null -w '%{http_code}' "https://${WEBMIN_BIND_IP}:${WEBMIN_PORT}/")"
echo "https://${WEBMIN_BIND_IP}:${WEBMIN_PORT}/ -> HTTP ${HTTP_CODE}"
if [ "${HTTP_CODE}" != "200" ]; then
  echo "FAIL: expected HTTP 200 on loopback Webmin endpoint" >&2
  exit 1
fi
echo "PASS: loopback HTTPS endpoint responded with HTTP 200."

echo ""
echo "=== 4. Active System Binaries (Firewall / SSH / DNS / DHCP) ==="
for bin in iptables nft ufw firewall-cmd named dhcpd kea-dhcp4 sshd journalctl; do
  printf "  %-14s: %s\n" "${bin}" "$(command -v "${bin}" || echo not-installed)"
done
