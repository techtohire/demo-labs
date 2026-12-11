#!/usr/bin/env bash
set -euo pipefail

echo "Stopping official Wazuh services cleanly (VM and data are preserved)..."
for svc in wazuh-dashboard wazuh-manager wazuh-indexer; do
  sudo systemctl stop "$svc"
  echo "  ${svc}: $(systemctl is-active "$svc" || true)"
done

echo ""
echo "Confirming no Wazuh ports remain listening:"
REMAINING="$(sudo ss -tulnp | grep -E 'wazuh|opensearch|node|:443\b|:9200\b|:9300\b|:55000\b|:1514\b|:1515\b' || true)"
if [ -z "${REMAINING}" ]; then
  echo "OK: Zero Wazuh listeners active."
else
  echo "${REMAINING}"
fi
