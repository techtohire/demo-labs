#!/usr/bin/env bash
set -euo pipefail

# Fetch standard IETF RFC MIBs required by prom/snmp-generator at generate time.
# Downloaded MIBs are kept under generator/mibs/ and excluded from git.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MIB_DIR="${SCRIPT_DIR}/mibs"

NET_SNMP_BASE="https://raw.githubusercontent.com/net-snmp/net-snmp/v5.9/mibs"
BGP4_MIB_URL="https://raw.githubusercontent.com/librenms/librenms/master/mibs/BGP4-MIB"

CURL_OPTS=(-fsSL --retry 3 --retry-delay 2)

mkdir -p "${MIB_DIR}"

echo "Fetching RFC MIBs into ${MIB_DIR}..."

for mib in SNMPv2-SMI SNMPv2-TC SNMPv2-CONF SNMPv2-MIB IANAifType-MIB IF-MIB; do
  echo "  - ${mib}"
  curl "${CURL_OPTS[@]}" -o "${MIB_DIR}/${mib}" "${NET_SNMP_BASE}/${mib}.txt"
done

echo "  - BGP4-MIB (RFC 4273)"
curl "${CURL_OPTS[@]}" -o "${MIB_DIR}/BGP4-MIB" "${BGP4_MIB_URL}"

echo "Done. Fetched $(ls -1 "${MIB_DIR}" | wc -l) MIB files into ${MIB_DIR}."
