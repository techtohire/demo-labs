#!/usr/bin/env bash
# verify.sh - Read-only health check for the isolated FreeIPA lab server
# Checks hostname/FQDN, ipactl service status, HTTPS /ipa/ui/ response,
# and optional Kerberos ticket / ipa CLI reachability.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -f "$SCRIPT_DIR/.env" ]]; then
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/.env"
fi

IPA_HOSTNAME="${IPA_HOSTNAME:-$(hostname -f)}"

echo "==> 1. Hostname and FQDN check"
echo "    hostname -f: $(hostname -f)"
echo "    /etc/hostname: $(cat /etc/hostname 2>/dev/null || echo 'missing')"

echo "==> 2. FreeIPA service status (ipactl status)"
if [[ "$(id -u)" -eq 0 ]]; then
  ipactl status
else
  sudo ipactl status
fi

echo "==> 3. HTTPS /ipa/ui/ endpoint check"
HTTP_CODE=$(curl -sk -o /dev/null -w "%{http_code}" "https://${IPA_HOSTNAME}/ipa/ui/")
echo "    GET https://${IPA_HOSTNAME}/ipa/ui/ -> HTTP ${HTTP_CODE}"

echo "==> 4. Special page check (/ipa/ui/reset_password.html or /ipa/ui/password_reset.html)"
for p in /ipa/ui/ /ipa/config/unauthorized.html /ipa/config/ssbrowser.html; do
  CODE=$(curl -sk -o /dev/null -w "%{http_code}" "https://${IPA_HOSTNAME}${p}")
  echo "    GET ${p} -> HTTP ${CODE}"
done

echo "==> 5. Kerberos ticket check (klist)"
if klist -s 2>/dev/null; then
  klist
  echo "==> 6. Read-only IPA CLI checks"
  ipa ping
  ipa user-find --sizelimit=10
  ipa hbacrule-find
else
  echo "    No active Kerberos ticket in current shell. Run 'kinit admin' to test ipa CLI commands."
fi
