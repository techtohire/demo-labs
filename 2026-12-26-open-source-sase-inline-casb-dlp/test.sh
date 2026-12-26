set -euo pipefail
source tools.sh
check() {
  expected=$1; shift
  echo "$*"
  result=$(client "$@" 2>&1 || true)
  echo "$result"
  grep -Fq "$expected" <<<"$result"
}
check TLSv1.3 tls
check mitmproxy leaf
check 'CN=saas-app' origin
check team.example spoof
check '200' read
check 'null' direct
for verb in upload replace; do
  check 201 "$verb" direct
  check 403 "$verb"
done
check 200 post clean
check 200 post 4111111111111112
check CARD_LUHN post 4111111111111111
check SSN post 000-12-3456
check AWS_KEY_ID post AKIA0000000000000000
check GITHUB_TOKEN post ghp_$(printf '0%.0s' {1..36})
check STRIPE_SECRET post sk_live_$(printf '0%.0s' {1..24})
alerts
check '(60)' reject
check '(90)' pin
check '(7)' offline
bypass
check 200 pin
check team.example read
