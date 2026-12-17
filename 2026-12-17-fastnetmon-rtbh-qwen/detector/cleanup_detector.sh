#!/usr/bin/env bash
# Cleanup script for the FastNetMon + GoBGP detector node (ci / 10.20.0.50).
# Modes:
#   default (no flags): clear any active FastNetMon bans and GoBGP /32 blackhole RIB entries
#                       while keeping gobgpd and fastnetmon running cleanly.
#   --clear-logs:       also clear /var/log/fastnetmon_rtbh/* and /var/log/fastnetmon_attacks/*.
#   --teardown:         stop/disable fastnetmon & gobgpd and remove added config/override/notify files.

set -euo pipefail

CI_IP="${CI_IP:-192.168.122.66}"
CI_USER="${CI_USER:-netops}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
SSH_OPTS=(-i "$SSH_KEY" -o StrictHostKeyChecking=no -o BatchMode=yes)

MODE="reset"
CLEAR_LOGS="false"
for arg in "$@"; do
  case "$arg" in
    --teardown) MODE="teardown" ;;
    --clear-logs) CLEAR_LOGS="true" ;;
    *) echo "Usage: $0 [--clear-logs] [--teardown]" >&2; exit 2 ;;
  esac
done

if [ "$MODE" = "teardown" ]; then
  echo "[teardown] Stopping fastnetmon and gobgpd and removing added detector configs on ci (${CI_IP})"
  ssh -n "${SSH_OPTS[@]}" "${CI_USER}@${CI_IP}" "
    set -euo pipefail
    sudo systemctl disable --now fastnetmon gobgpd 2>/dev/null || true
    sudo rm -f /etc/gobgpd.conf /usr/local/bin/fastnetmon-rtbh-notify.sh
    sudo rm -rf /etc/systemd/system/fastnetmon.service.d /var/log/fastnetmon_rtbh /var/log/fastnetmon_attacks
    sudo systemctl daemon-reload
    echo 'Teardown complete.'
  "
  exit 0
fi

echo "[reset] Clearing any active FastNetMon bans and GoBGP IPv4 RIB entries on ci (${CI_IP})"
ssh -n "${SSH_OPTS[@]}" "${CI_USER}@${CI_IP}" "
  set -euo pipefail
  if command -v fastnetmon_api_client >/dev/null 2>&1; then
    for entry in \$(fastnetmon_api_client get_banlist 2>/dev/null || true); do
      ip=\"\${entry%%/*}\"
      [ -n \"\$ip\" ] && fastnetmon_api_client unban \"\$ip\" || true
    done
  fi
  if command -v gobgp >/dev/null 2>&1; then
    gobgp global rib del all -a ipv4 2>/dev/null || true
  fi
  if [ '${CLEAR_LOGS}' = 'true' ]; then
    sudo rm -f /var/log/fastnetmon_rtbh/* /var/log/fastnetmon_attacks/*
  fi
  echo 'Active banlist:' \$(fastnetmon_api_client get_banlist 2>/dev/null || echo 'none')
  gobgp global rib -a ipv4 || true
"
