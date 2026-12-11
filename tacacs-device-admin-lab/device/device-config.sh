#!/usr/bin/env bash
set -euo pipefail

CONFIG_FILE="/etc/device-lab/running-config.conf"

if [[ "${EUID}" -ne 0 ]]; then
    echo "ERROR: device-config must be executed as root" >&2
    exit 1
fi

if [[ $# -lt 2 ]]; then
    echo "Usage: device-config <hostname|description|banner> <value>" >&2
    exit 2
fi

SUBCMD="$1"
shift
VALUE="$*"

case "${SUBCMD}" in
    hostname|description|banner)
        ;;
    *)
        echo "ERROR: unsupported configuration parameter '${SUBCMD}'" >&2
        exit 2
        ;;
esac

if [[ -z "${VALUE}" ]]; then
    echo "ERROR: value for '${SUBCMD}' cannot be empty" >&2
    exit 2
fi

# Reject newlines to preserve line-oriented config integrity
if [[ "${VALUE}" == *$'\n'* || "${VALUE}" == *$'\r'* ]]; then
    echo "ERROR: value cannot contain newlines" >&2
    exit 2
fi

mkdir -p "$(dirname "${CONFIG_FILE}")"
if [[ ! -f "${CONFIG_FILE}" ]]; then
    printf '%s\n' '# Simulated Network Device Running Configuration' > "${CONFIG_FILE}"
fi

TMP_FILE="$(mktemp "${CONFIG_FILE}.XXXXXX")"
trap 'rm -f "${TMP_FILE}"' EXIT

UPDATED=0
while IFS= read -r line || [[ -n "${line}" ]]; do
    if [[ "${line}" == "${SUBCMD} "* ]]; then
        printf '%s %s\n' "${SUBCMD}" "${VALUE}" >> "${TMP_FILE}"
        UPDATED=1
    else
        printf '%s\n' "${line}" >> "${TMP_FILE}"
    fi
done < "${CONFIG_FILE}"

if [[ "${UPDATED}" -eq 0 ]]; then
    printf '%s %s\n' "${SUBCMD}" "${VALUE}" >> "${TMP_FILE}"
fi

chown root:root "${TMP_FILE}"
chmod 0644 "${TMP_FILE}"
mv "${TMP_FILE}" "${CONFIG_FILE}"
trap - EXIT

echo "Configuration updated: ${SUBCMD} ${VALUE}"
