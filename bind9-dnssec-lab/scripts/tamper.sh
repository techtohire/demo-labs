#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SIGNED_ZONE="${REPO_ROOT}/generated/zones/db.lab.example.signed"
GOOD_IP="192.0.2.10"
TAMPERED_IP="192.0.2.99"

if [[ ! -f "${SIGNED_ZONE}" ]]; then
  echo "ERROR: Signed zone not found at ${SIGNED_ZONE}. Run 'make up' or './scripts/setup.sh' first." >&2
  exit 1
fi

cd "${REPO_ROOT}"

# Ensure file mtime strictly advances beyond the previous second so BIND9
# always detects the change when executing `rndc reload lab.example`.
OLD_MTIME="$(stat -c %Y "${SIGNED_ZONE}")"
NOW_EPOCH="$(date +%s)"
if [[ "${NOW_EPOCH}" -le "${OLD_MTIME}" ]]; then
  sleep 1
fi

if grep -Eq "^app\.lab\.example\..*\bIN[[:space:]]+A[[:space:]]+${GOOD_IP}\b" "${SIGNED_ZONE}"; then
  TMP_FILE="$(mktemp)"
  trap 'rm -f "${TMP_FILE}"' EXIT
  sed -E "/^app\.lab\.example\..*\bIN[[:space:]]+A[[:space:]]+${GOOD_IP}\b/s/${GOOD_IP}/${TAMPERED_IP}/" "${SIGNED_ZONE}" > "${TMP_FILE}"
  if ! grep -Eq "^app\.lab\.example\..*\bIN[[:space:]]+A[[:space:]]+${TAMPERED_IP}\b" "${TMP_FILE}"; then
    echo "ERROR: Failed to tamper app.lab.example A record in ${SIGNED_ZONE}." >&2
    exit 1
  fi
  cat "${TMP_FILE}" > "${SIGNED_ZONE}"
  chmod 0644 "${SIGNED_ZONE}"
  echo "==> Tampered app.lab.example A record (${GOOD_IP} -> ${TAMPERED_IP}) WITHOUT re-signing."
elif grep -Eq "^app\.lab\.example\..*\bIN[[:space:]]+A[[:space:]]+${TAMPERED_IP}\b" "${SIGNED_ZONE}"; then
  touch "${SIGNED_ZONE}"
  echo "==> Zone already contains tampered app.lab.example A record (${TAMPERED_IP}); reloading."
else
  echo "ERROR: Could not find app.lab.example A record (${GOOD_IP} or ${TAMPERED_IP}) in ${SIGNED_ZONE}." >&2
  exit 1
fi

echo "==> Reloading lab.example on auth"
docker compose exec -T auth rndc reload lab.example

# Wait until auth finishes asynchronous reload and serves the tampered A record
for _ in $(seq 1 25); do
  CURRENT="$(docker compose exec -T auth dig @127.0.0.1 +short app.lab.example A 2>/dev/null | tr -d '\r' || true)"
  if [[ "${CURRENT}" == "${TAMPERED_IP}" ]]; then
    break
  fi
  sleep 0.2
done

CURRENT="$(docker compose exec -T auth dig @127.0.0.1 +short app.lab.example A 2>/dev/null | tr -d '\r' || true)"
if [[ "${CURRENT}" != "${TAMPERED_IP}" ]]; then
  echo "ERROR: auth did not serve tampered IP ${TAMPERED_IP} after reload (got: '${CURRENT}')." >&2
  exit 1
fi

echo "==> Flushing resolver cache"
docker compose exec -T resolver rndc flush

echo "==> Tamper active: auth now serves app.lab.example -> ${TAMPERED_IP} with stale RRSIG."
