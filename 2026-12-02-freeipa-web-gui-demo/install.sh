#!/usr/bin/env bash
# install.sh - Safe, isolated FreeIPA server installation on Fedora / RHEL
# Follows the official FreeIPA Quick Start Guide:
# https://www.freeipa.org/page/Quick_Start_Guide
#
# Run as root (or via sudo) inside your isolated lab VM.
# WARNING: Do NOT expose LDAP, Kerberos, HTTP, HTTPS, DNS, or NTP ports
# to a public network or untrusted LAN. Use an isolated virtual switch.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${1:-$SCRIPT_DIR/.env}"

if [[ -f "$ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$ENV_FILE"
else
  echo "No .env file found at $ENV_FILE. Copy sample.env to .env and review passwords first." >&2
  exit 1
fi

IPA_HOSTNAME="${IPA_HOSTNAME:-server.ipa.test}"
IPA_DOMAIN="${IPA_DOMAIN:-ipa.test}"
IPA_REALM="${IPA_REALM:-IPA.TEST}"
IPA_SETUP_DNS="${IPA_SETUP_DNS:-1}"
IPA_SERVER_IP="${IPA_SERVER_IP:-$(hostname -I | awk '{print $1}')}"

if [[ -z "${IPA_DM_PASSWORD:-}" || -z "${IPA_ADMIN_PASSWORD:-}" ]]; then
  echo "IPA_DM_PASSWORD and IPA_ADMIN_PASSWORD must be set in $ENV_FILE." >&2
  exit 1
fi

echo "==> Step 1: Checking supported platform and RAM"
if [[ -f /etc/os-release ]]; then
  . /etc/os-release
  echo "    OS: ${PRETTY_NAME:-unknown}"
fi
MEM_MB=$(awk '/MemTotal/ {printf "%d", $2/1024}' /proc/meminfo)
echo "    RAM: ${MEM_MB} MB (official docs: 1.2 GB minimum with CA, 2 GB recommended for demo/test)"

echo "==> Step 2: Setting static FQDN ($IPA_HOSTNAME) and /etc/hosts (FQDN first)"
hostnamectl set-hostname "$IPA_HOSTNAME"
SHORT_HOST="${IPA_HOSTNAME%%.*}"
if ! grep -qE "^${IPA_SERVER_IP}[[:space:]]+${IPA_HOSTNAME}\b" /etc/hosts; then
  printf '%s %s %s\n' "$IPA_SERVER_IP" "$IPA_HOSTNAME" "$SHORT_HOST" >> /etc/hosts
fi

echo "==> Step 3: Installing official FreeIPA packages via dnf"
if [[ "$IPA_SETUP_DNS" == "1" ]]; then
  dnf install -y freeipa-server freeipa-server-dns
else
  dnf install -y freeipa-server
fi

echo "==> Step 4: Configuring firewalld (if active)"
if systemctl is-active --quiet firewalld; then
  if firewall-cmd --get-services | grep -qw freeipa-4; then
    firewall-cmd --add-service=freeipa-4 --add-service=dns --add-service=ntp
    firewall-cmd --add-service=freeipa-4 --add-service=dns --add-service=ntp --permanent
  else
    firewall-cmd --add-service=freeipa-ldap --add-service=freeipa-ldaps --add-service=dns --add-service=ntp
    firewall-cmd --add-service=freeipa-ldap --add-service=freeipa-ldaps --add-service=dns --add-service=ntp --permanent
  fi
fi

echo "==> Step 5: Running ipa-server-install"
INSTALL_ARGS=(
  --unattended
  --hostname="$IPA_HOSTNAME"
  --domain="$IPA_DOMAIN"
  --realm="$IPA_REALM"
  --ds-password="$IPA_DM_PASSWORD"
  --admin-password="$IPA_ADMIN_PASSWORD"
  --mkhomedir
)

if [[ "$IPA_SETUP_DNS" == "1" ]]; then
  INSTALL_ARGS+=(--setup-dns --no-forwarders --no-reverse)
fi

ipa-server-install "${INSTALL_ARGS[@]}"

echo "==> FreeIPA server installation complete."
echo "    Web UI access point: https://${IPA_HOSTNAME}/ipa/ui/"
echo "    Next: run ./verify.sh to confirm services and Web UI health."
