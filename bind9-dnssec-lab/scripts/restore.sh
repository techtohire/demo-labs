#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SIGNED_ZONE="${REPO_ROOT}/generated/zones/db.lab.example.signed"
GOOD_ZONE="${REPO_ROOT}/generated/zones/db.lab.example.signed.good"
GOOD_IP="192.0.2.10"

if [[ ! -f "${GOOD_ZONE}" ]]; then
  echo "ERROR: Pristine signed zone backup not found at ${GOOD_ZONE}. Run 'make up' or './scripts/setup.sh' first." >&2
  exit 1
fi

cd "${REPO_ROOT}"

# Ensure file mtime strictly advances beyond the previous second so BIND9
# always detects the restored zone on `rndc reload lab.example`.
if [[ -f "${SIGNED_ZONE}" ]]; then
  OLD_MTIME="$(stat -c %Y "${SIGNED_ZONE}")"
  NOW_EPOCH="$(date +%s)"
  if [[ "${NOW_EPOCH}" -le "${OLD_MTIME}" ]]; then
    sleep 1
  fi
fi

cat "${GOOD_ZONE}" > "${SIGNED_ZONE}"
chmod 0644 "${SIGNED_ZONE}"
echo "==> Restored pristine signed zone from ${GOOD_ZONE}"

echo "==> Reloading lab.example on auth"
docker compose exec -T auth rndc reload lab.example

# Wait until auth finishes asynchronous reload and serves the valid A record
for _ in $(seq 1 25); do
  CURRENT="$(docker compose exec -T auth dig @127.0.0.1 +short app.lab.example A 2>/dev/null | tr -d '\r' || true)"
  if [[ "${CURRENT}" == "${GOOD_IP}" ]]; then
    break
  fi
  sleep 0.2
done

CURRENT="$(docker compose exec -T auth dig @127.0.0.1 +short app.lab.example A 2>/dev/null | tr -d '\r' || true)"
if [[ "${CURRENT}" != "${GOOD_IP}" ]]; then
  echo "ERROR: auth did not serve restored IP ${GOOD_IP} after reload (got: '${CURRENT}')." >&2
  exit 1
fi

echo "==> Flushing resolver cache"
docker compose exec -T resolver rndc flush

echo "==> Restore complete: auth now serves valid signed app.lab.example -> ${GOOD_IP}."
