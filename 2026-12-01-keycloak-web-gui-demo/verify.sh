#!/usr/bin/env bash
set -euo pipefail

KC_HTTP_HOST="${KC_HTTP_HOST:-127.0.0.1}"
KC_HTTP_PORT="${KC_HTTP_PORT:-8080}"
KEYCLOAK_HOME="${KEYCLOAK_HOME:-/opt/keycloak}"

echo "=== 1. Java and Keycloak versions ==="
java -version 2>&1 | head -n 2
"${KEYCLOAK_HOME}/bin/kc.sh" --version | head -n 3

echo "=== 2. Service status ==="
systemctl is-active keycloak-lab.service

echo "=== 3. Loopback-only listener verification (must be 127.0.0.1:${KC_HTTP_PORT}) ==="
LISTENERS="$(ss -tlnp | grep ":${KC_HTTP_PORT} " || true)"
echo "${LISTENERS}"
if echo "${LISTENERS}" | grep -qE "0\.0\.0\.0:${KC_HTTP_PORT}|\*:${KC_HTTP_PORT}|\[::\]:${KC_HTTP_PORT}"; then
  echo "FAIL: Keycloak is listening on a wildcard address instead of loopback!" >&2
  exit 1
fi
if ! echo "${LISTENERS}" | grep -qE "(127\.0\.0\.1|\[::ffff:127\.0\.0\.1\]):${KC_HTTP_PORT}"; then
  echo "FAIL: Expected listener on 127.0.0.1:${KC_HTTP_PORT} not found." >&2
  exit 1
fi
echo "PASS: Loopback-only listener confirmed on 127.0.0.1:${KC_HTTP_PORT}"

echo "=== 4. Master realm OpenID Connect discovery ==="
curl -fsS "http://${KC_HTTP_HOST}:${KC_HTTP_PORT}/realms/master/.well-known/openid-configuration" \
  | jq '{issuer, authorization_endpoint, token_endpoint}'

if curl -fsS "http://${KC_HTTP_HOST}:${KC_HTTP_PORT}/realms/netlab/.well-known/openid-configuration" >/dev/null 2>&1; then
  echo "=== 5. Lab realm (netlab) OpenID Connect discovery ==="
  curl -fsS "http://${KC_HTTP_HOST}:${KC_HTTP_PORT}/realms/netlab/.well-known/openid-configuration" \
    | jq '{issuer, authorization_endpoint, token_endpoint, end_session_endpoint}'
fi

echo "=== VERIFY PASSED ==="
