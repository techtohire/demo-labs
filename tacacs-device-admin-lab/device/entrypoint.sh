#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${TACACS_ENV_FILE:-/etc/tacacs-lab/lab-fixtures.env}"

if [[ ! -r "${ENV_FILE}" ]]; then
    echo "ERROR: lab fixtures env file not found or not readable: ${ENV_FILE}" >&2
    exit 1
fi

# shellcheck disable=SC1090
set -a
source "${ENV_FILE}"
set +a

: "${TACACS_SERVER_IP:?TACACS_SERVER_IP must be set in ${ENV_FILE}}"
: "${TACACS_SHARED_SECRET:?TACACS_SHARED_SECRET must be set in ${ENV_FILE}}"

# Configure /etc/pam.d/sshd at startup using the mounted lab fixtures.
# Deliberately omit pam_unix from auth (local stub accounts are locked)
# and omit pam_loginuid from session (incompatible with unprivileged containers).
cat > /etc/pam.d/sshd <<EOF
# PAM configuration for SSHD using TACACS+ (pam_tacplus)
auth       required     pam_tacplus.so server=${TACACS_SERVER_IP} secret=${TACACS_SHARED_SECRET} debug
account    required     pam_tacplus.so server=${TACACS_SERVER_IP} secret=${TACACS_SHARED_SECRET} service=shell protocol=ssh debug
password   required     pam_deny.so
session    required     pam_tacplus.so server=${TACACS_SERVER_IP} secret=${TACACS_SHARED_SECRET} service=shell protocol=ssh debug
session    optional     pam_env.so
session    optional     pam_limits.so
EOF
chmod 0644 /etc/pam.d/sshd

# Ensure root-owned running-config exists with expected permissions
mkdir -p /etc/device-lab /run/sshd
if [[ ! -f /etc/device-lab/running-config.conf ]]; then
    cat > /etc/device-lab/running-config.conf <<EOF
# Simulated Network Device Running Configuration
hostname ${DEVICE_HOSTNAME:-edge-rtr-01.lab.internal}
description Lab Edge Router
banner Authorized TACACS+ Administrative Access Only
EOF
fi
chown root:root /etc/device-lab/running-config.conf
chmod 0644 /etc/device-lab/running-config.conf

sshd -t
echo "Starting sshd with TACACS+ PAM backend (${TACACS_SERVER_IP}:${TACACS_PORT:-49})..."
exec /usr/sbin/sshd -D -e
