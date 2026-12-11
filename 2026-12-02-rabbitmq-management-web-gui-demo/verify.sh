#!/usr/bin/env bash
# Verify RabbitMQ service health, rabbitmq_management plugin status,
# loopback-only Management HTTP listener (127.0.0.1:15672), and absence
# of any wildcard (0.0.0.0 or [::]) Management listener.

set -euo pipefail

MGMT_IP="${RABBITMQ_MGMT_IP:-127.0.0.1}"
MGMT_PORT="${RABBITMQ_MGMT_PORT:-15672}"
AMQP_PORT="${RABBITMQ_AMQP_PORT:-5672}"

echo "=== 1. Systemd Service Status ==="
sudo systemctl is-active --quiet rabbitmq-server && echo "PASS: rabbitmq-server is active"

echo ""
echo "=== 2. Enabled Plugins ==="
PLUGINS="$(sudo rabbitmq-plugins list -e -m -q)"
if grep -qx "rabbitmq_management" <<< "${PLUGINS}"; then
  echo "PASS: rabbitmq_management plugin is enabled"
else
  echo "FAIL: rabbitmq_management plugin is not enabled"
  exit 1
fi

echo ""
echo "=== 3. RabbitMQ Reported Listeners ==="
sudo rabbitmq-diagnostics -s listeners

echo ""
echo "=== 4. Socket Check (ss -ltnp) ==="
SS_OUT="$(sudo ss -ltnp | grep -E ":(${MGMT_PORT}|${AMQP_PORT})\b" || true)"
echo "${SS_OUT}"

# Confirm loopback bind on 127.0.0.1:15672
if echo "${SS_OUT}" | grep -qE "127\.0\.0\.1:${MGMT_PORT}\b"; then
  echo "PASS: Management UI is bound to ${MGMT_IP}:${MGMT_PORT}"
else
  echo "FAIL: Management UI is NOT bound to ${MGMT_IP}:${MGMT_PORT}"
  exit 1
fi

# Confirm NO wildcard listener on port 15672 (0.0.0.0:15672, *:15672, [::]:15672)
if echo "${SS_OUT}" | grep -qE "(0\.0\.0\.0|\*|\[::\]):${MGMT_PORT}\b"; then
  echo "FAIL: Wildcard Management listener detected on port ${MGMT_PORT}!"
  exit 1
else
  echo "PASS: No public or wildcard Management listener on port ${MGMT_PORT}"
fi

# Confirm NO wildcard AMQP listener on port 5672
if echo "${SS_OUT}" | grep -qE "(0\.0\.0\.0|\*|\[::\]):${AMQP_PORT}\b"; then
  echo "FAIL: Wildcard AMQP listener detected on port ${AMQP_PORT}!"
  exit 1
else
  echo "PASS: No public or wildcard AMQP listener on port ${AMQP_PORT}"
fi

echo ""
echo "=== 5. Localhost HTTP Check ==="
HTTP_CODE="$(curl -s -o /dev/null -w '%{http_code}' "http://${MGMT_IP}:${MGMT_PORT}/")"
if [[ "${HTTP_CODE}" == "200" ]]; then
  echo "PASS: http://${MGMT_IP}:${MGMT_PORT}/ returned HTTP 200"
else
  echo "FAIL: Expected HTTP 200 from http://${MGMT_IP}:${MGMT_PORT}/, got ${HTTP_CODE}"
  exit 1
fi

echo ""
echo "All RabbitMQ Management loopback verification checks passed."
