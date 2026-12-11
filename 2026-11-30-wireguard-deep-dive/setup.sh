#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "[1/5] Ensuring local WireGuard lab image is built..."
if ! docker image inspect wg-deep-dive-lab:local >/dev/null 2>&1 || [[ "${1:-}" == "--rebuild" ]]; then
  docker build -t wg-deep-dive-lab:local .
fi

echo "[2/5] Generating fresh throwaway Curve25519 keys and optional PSK..."
rm -rf generated
mkdir -p generated/site-a generated/site-b
chmod 700 generated generated/site-a generated/site-b

read -r SITE_A_PRIV SITE_A_PUB SITE_B_PRIV SITE_B_PUB PSK < <(
  docker run --rm wg-deep-dive-lab:local sh -c '
    a_priv=$(wg genkey)
    a_pub=$(printf "%s" "$a_priv" | wg pubkey)
    b_priv=$(wg genkey)
    b_pub=$(printf "%s" "$b_priv" | wg pubkey)
    psk=$(wg genpsk)
    printf "%s %s %s %s %s\n" "$a_priv" "$a_pub" "$b_priv" "$b_pub" "$psk"
  '
)

umask 077
sed \
  -e "s|__PLACEHOLDER_SITE_A_PRIVATE_KEY__|${SITE_A_PRIV}|g" \
  -e "s|__PLACEHOLDER_SITE_B_PUBLIC_KEY__|${SITE_B_PUB}|g" \
  -e "s|__PLACEHOLDER_PRESHARED_KEY__|${PSK}|g" \
  templates/site-a-wg0.conf.tmpl > generated/site-a/wg0.conf

sed \
  -e "s|__PLACEHOLDER_SITE_B_PRIVATE_KEY__|${SITE_B_PRIV}|g" \
  -e "s|__PLACEHOLDER_SITE_A_PUBLIC_KEY__|${SITE_A_PUB}|g" \
  -e "s|__PLACEHOLDER_PRESHARED_KEY__|${PSK}|g" \
  templates/site-b-wg0.conf.tmpl > generated/site-b/wg0.conf

chmod 600 generated/site-a/wg0.conf generated/site-b/wg0.conf

echo "[3/5] Starting containers (zero published host ports, internal private networks)..."
docker compose down -v --remove-orphans >/dev/null 2>&1 || true
docker compose up -d

echo "[4/5] Bringing up kernel WireGuard interfaces (wg0) on site-a and site-b..."
docker exec wg-lab-site-a wg-quick up wg0
docker exec wg-lab-site-b wg-quick up wg0

echo "[5/5] Adding static route on client behind site-a..."
docker exec wg-lab-client ip route replace 10.10.2.0/24 via 10.10.1.2
docker exec wg-lab-client ip route replace 10.200.0.0/24 via 10.10.1.2

echo ""
echo "Lab is up!"
echo "  Site A public key : ${SITE_A_PUB}"
echo "  Site B public key : ${SITE_B_PUB}"
echo "  Run verification  : ./tests/run-tests.sh"
echo "  Tear down lab     : ./teardown.sh"
