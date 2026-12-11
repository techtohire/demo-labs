#!/usr/bin/env bash
# cli-walkthrough.sh - Guided FreeIPA CLI walkthrough matching the official
# Quick Start Guide and Workshop Units 3 & 4 (users, groups, HBAC).
#
# SAFETY DEFAULT: EXECUTE=0 (dry-run; prints commands without modifying FreeIPA).
# To actually create the demo user, group, hostgroup, and HBAC rule, run:
#   EXECUTE=1 ./cli-walkthrough.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -f "$SCRIPT_DIR/.env" ]]; then
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/.env"
fi

EXECUTE="${EXECUTE:-0}"
DEMO_USER="${DEMO_USER:-alice}"
DEMO_FIRST="${DEMO_FIRST:-Alice}"
DEMO_LAST="${DEMO_LAST:-Example}"
DEMO_GROUP="${DEMO_GROUP:-sysadmin}"
DEMO_HOSTGROUP="${DEMO_HOSTGROUP:-webservers}"
DEMO_HBAC_RULE="${DEMO_HBAC_RULE:-sysadmin_webservers}"

run_cmd() {
  echo "+ $*"
  if [[ "$EXECUTE" == "1" ]]; then
    "$@"
  else
    echo "  [DRY-RUN] Set EXECUTE=1 to run this write step."
  fi
}

echo "=================================================================="
echo "FreeIPA CLI Walkthrough (EXECUTE=${EXECUTE})"
echo "=================================================================="

echo ""
echo "--- Read-only inspection (always safe) ---"
echo "+ ipa help topics"
ipa help topics | head -n 20 || true
echo "+ ipa user-find"
ipa user-find || true
echo "+ ipa hbacrule-find"
ipa hbacrule-find || true

echo ""
echo "--- Optional write steps (gated by EXECUTE=1) ---"
# 1. Add a user (per Quick Start Guide & Workshop Unit 3)
run_cmd ipa user-add "$DEMO_USER" --first="$DEMO_FIRST" --last="$DEMO_LAST"

# 2. Set a temporary password (user must change it on first login)
# Note: in interactive mode, run: ipa passwd "$DEMO_USER"
echo "+ ipa passwd ${DEMO_USER}   # (interactive; sets a temporary password)"

# 3. Create a user group and add the user to it
run_cmd ipa group-add "$DEMO_GROUP" --desc="System Administrators"
run_cmd ipa group-add-member "$DEMO_GROUP" --users="$DEMO_USER"

# 4. Create a host group and an HBAC rule (per Workshop Unit 4)
run_cmd ipa hostgroup-add "$DEMO_HOSTGROUP" --desc="Lab Web Servers"
run_cmd ipa hbacrule-add "$DEMO_HBAC_RULE" --desc="Allow sysadmin group on webservers"
run_cmd ipa hbacrule-add-host "$DEMO_HBAC_RULE" --hostgroups="$DEMO_HOSTGROUP"
run_cmd ipa hbacrule-add-user "$DEMO_HBAC_RULE" --groups="$DEMO_GROUP"
run_cmd ipa hbacrule-mod "$DEMO_HBAC_RULE" --servicecat=all

echo ""
echo "--- Testing HBAC evaluation (read-only) ---"
echo "+ ipa hbactest --user=${DEMO_USER} --host=$(hostname -f) --service=sshd"
if [[ "$EXECUTE" == "1" ]]; then
  ipa hbactest --user="$DEMO_USER" --host="$(hostname -f)" --service=sshd || true
else
  echo "  [DRY-RUN] Set EXECUTE=1 after creating objects to evaluate HBAC rules."
fi
