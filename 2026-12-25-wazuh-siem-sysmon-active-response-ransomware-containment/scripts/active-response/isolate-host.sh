#!/usr/bin/env bash
# Wazuh Active Response Script: Safe Host Network Containment via nftables
# Preserves ONLY Wazuh Manager TCP/1514-1515 & SOC Forensics Jump Host while blocking all lateral/C2 traffic!
# Install at: /var/ossec/active-response/bin/isolate-host.sh (chmod 750 root:wazuh)
set -euo pipefail

WAZUH_MANAGER_IP="${WAZUH_MANAGER_IP:-10.80.10.20}"
SOC_JUMP_IP="${SOC_JUMP_IP:-10.80.20.10}"
LOG_FILE="/var/ossec/logs/active-responses.log"

read -r INPUT_JSON || INPUT_JSON="{}"
ACTION="$(python3 -c 'import json,sys; d=json.loads(sys.argv[1]); print(d.get("command",""))' "${INPUT_JSON}" 2>/dev/null || echo "")"

log_msg() {
  printf '%s isolate-host.sh: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" >> "${LOG_FILE}" 2>/dev/null || true
}

apply_isolation() {
  nft add table inet wazuh_quarantine 2>/dev/null || true
  nft flush table inet wazuh_quarantine
  nft add chain inet wazuh_quarantine input '{ type filter hook input priority -10; policy drop; }'
  nft add chain inet wazuh_quarantine output '{ type filter hook output priority -10; policy drop; }'
  nft add rule inet wazuh_quarantine input iif lo accept
  nft add rule inet wazuh_quarantine output oif lo accept
  nft add rule inet wazuh_quarantine input ct state established,related accept
  nft add rule inet wazuh_quarantine output ct state established,related accept
  # Always preserve Wazuh Agent <-> Manager telemetry channel (TCP 1514/1515)
  nft add rule inet wazuh_quarantine output ip daddr "${WAZUH_MANAGER_IP}" tcp dport '{ 1514, 1515 }' accept
  # Preserve SOC incident response SSH jump host for live memory/disk forensics
  nft add rule inet wazuh_quarantine input ip saddr "${SOC_JUMP_IP}" tcp dport 22 accept
  log_msg "ISOLATED host via nftables inet/wazuh_quarantine (allowed manager=${WAZUH_MANAGER_IP}, soc=${SOC_JUMP_IP})"
}

remove_isolation() {
  nft delete table inet wazuh_quarantine 2>/dev/null || true
  log_msg "REMOVED host isolation table inet/wazuh_quarantine"
}

case "${ACTION}" in
  add)
    apply_isolation
    ;;
  delete)
    remove_isolation
    ;;
  *)
    log_msg "Unsupported or empty Active Response command='${ACTION}'"
    exit 1
    ;;
esac
