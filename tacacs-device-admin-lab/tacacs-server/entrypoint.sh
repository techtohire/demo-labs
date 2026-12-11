#!/usr/bin/env bash
set -euo pipefail

CONFIG_FILE="${TAC_PLUS_NG_CONFIG:-/etc/tac_plus-ng/tac_plus-ng.cfg}"
TAC_BIN="$(command -v tac_plus-ng || echo /usr/local/sbin/tac_plus-ng)"

if [[ ! -x "${TAC_BIN}" ]]; then
    echo "ERROR: tac_plus-ng binary not found at ${TAC_BIN}" >&2
    exit 1
fi

if [[ ! -r "${CONFIG_FILE}" ]]; then
    echo "ERROR: configuration file not readable: ${CONFIG_FILE}" >&2
    exit 1
fi

mkdir -p /var/log/tac_plus-ng

echo "Validating ${CONFIG_FILE} with ${TAC_BIN} -P ..."
"${TAC_BIN}" -P "${CONFIG_FILE}"

echo "Starting tac_plus-ng in foreground..."
exec "${TAC_BIN}" -f "${CONFIG_FILE}"
