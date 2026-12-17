#!/usr/bin/env bash
# Reproducible idempotent installation & configuration of FastNetMon Community + GoBGP on ci (10.20.0.50).
# Runs from the lab VM (demo@demo-lab) and pushes pinned packages & configs to ci.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CI_IP="${CI_IP:-192.168.122.66}"
CI_USER="${CI_USER:-netops}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
SSH_OPTS=(-i "$SSH_KEY" -o StrictHostKeyChecking=no -o BatchMode=yes)

FASTNETMON_VER="1.2.6-1build4"
GOBGPD_VER="3.23.0-1ubuntu0.3"

echo "[1/5] Installing pinned packages on ci (${CI_IP}): fastnetmon=${FASTNETMON_VER} gobgpd=${GOBGPD_VER}"
ssh -n "${SSH_OPTS[@]}" "${CI_USER}@${CI_IP}" "
  set -euo pipefail
  sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    fastnetmon=${FASTNETMON_VER} gobgpd=${GOBGPD_VER}
  sudo mkdir -p /var/log/fastnetmon_rtbh /var/log/fastnetmon_attacks /etc/systemd/system/fastnetmon.service.d
  sudo chmod 755 /var/log/fastnetmon_rtbh /var/log/fastnetmon_attacks
"

echo "[2/5] Copying config files and notify script to ci"
scp "${SSH_OPTS[@]}" \
  "$SCRIPT_DIR/fastnetmon.conf" \
  "$SCRIPT_DIR/networks_list" \
  "$SCRIPT_DIR/networks_whitelist" \
  "$SCRIPT_DIR/gobgpd.conf" \
  "$SCRIPT_DIR/fastnetmon-rtbh-notify.sh" \
  "$SCRIPT_DIR/fastnetmon.service.override.conf" \
  "${CI_USER}@${CI_IP}:/tmp/"

echo "[3/5] Installing configs into /etc and /usr/local/bin on ci"
ssh -n "${SSH_OPTS[@]}" "${CI_USER}@${CI_IP}" "
  set -euo pipefail
  sudo install -m 644 /tmp/fastnetmon.conf /etc/fastnetmon.conf
  sudo install -m 644 /tmp/networks_list /etc/networks_list
  sudo install -m 644 /tmp/networks_whitelist /etc/networks_whitelist
  sudo install -m 644 /tmp/gobgpd.conf /etc/gobgpd.conf
  sudo install -m 755 /tmp/fastnetmon-rtbh-notify.sh /usr/local/bin/fastnetmon-rtbh-notify.sh
  sudo install -m 644 /tmp/fastnetmon.service.override.conf /etc/systemd/system/fastnetmon.service.d/override.conf
  rm -f /tmp/fastnetmon.conf /tmp/networks_list /tmp/networks_whitelist /tmp/gobgpd.conf \
        /tmp/fastnetmon-rtbh-notify.sh /tmp/fastnetmon.service.override.conf
"

echo "[4/5] Validating configs and restarting gobgpd + fastnetmon"
ssh -n "${SSH_OPTS[@]}" "${CI_USER}@${CI_IP}" "
  set -euo pipefail
  sudo gobgpd -f /etc/gobgpd.conf -d
  sudo systemctl daemon-reload
  sudo systemctl enable --now gobgpd
  sudo systemctl restart gobgpd
  sudo systemctl enable --now fastnetmon
  sudo systemctl restart fastnetmon
"

echo "[5/5] Verifying services, GoBGP neighbor, and sFlow socket"
ssh -n "${SSH_OPTS[@]}" "${CI_USER}@${CI_IP}" "
  set -euo pipefail
  sleep 2
  echo 'gobgpd:' \$(systemctl is-active gobgpd)
  echo 'fastnetmon:' \$(systemctl is-active fastnetmon)
  gobgp neighbor
  ss -ulnp | grep 6343 || true
"
