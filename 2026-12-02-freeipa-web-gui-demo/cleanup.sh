#!/usr/bin/env bash
# cleanup.sh - Non-destructive cleanup for the isolated FreeIPA lab
# Stops FreeIPA services cleanly WITHOUT uninstalling FreeIPA or deleting the VM.

set -euo pipefail

echo "==> Stopping FreeIPA services (ipactl stop)..."
if command -v ipactl >/dev/null 2>&1; then
  sudo ipactl stop || ipactl stop
  echo "==> Verifying service state..."
  sudo ipactl status || true
else
  echo "ipactl not found on this host."
fi

echo "==> Destroying any local Kerberos ticket cache (kdestroy)..."
if command -v kdestroy >/dev/null 2>&1; then
  kdestroy -A 2>/dev/null || kdestroy 2>/dev/null || true
fi

echo "==> Done. Services are stopped and the VM and its disk remain intact."
echo "    To resume later inside the VM, run: sudo ipactl start"
