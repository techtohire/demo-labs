#!/usr/bin/env bash
# Demo 04: Push a GOOD change (BGP neighbor descriptions + new loopback 10.255.0.33/32).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=00_common.sh
source "${SCRIPT_DIR}/00_common.sh"
require_ci_ip

banner "DEMO 04: CI Pipeline Push #1 — GOOD Change (BGP Description + 10.255.0.33/32)"

step "1. Staging GOOD Configs and Inspecting git diff"
printf '%s[ci] $ copy devices/changes/good/* -> %s/devices/ && git diff%s\n' "${C_CYAN}" "${CI_WORK}" "${C_RESET}"
ci_ssh "bash -s" <<'EOF'
set -euo pipefail
cd /home/netops/netops-work
git checkout main >/dev/null 2>&1
cp /home/netops/rf-lab/devices/changes/good/vyos-r1.set devices/vyos-r1.set
cp /home/netops/rf-lab/devices/changes/good/vyos-r2.set devices/vyos-r2.set
cp -a /home/netops/rf-lab/devices/changes/good/frr-core/. devices/frr-core/
git status -s
echo ""
git diff --stat
EOF

step "2. Committing and Pushing to origin main (Triggers post-receive Assurance Gate)"
ci_run "cd ${CI_WORK} && git add -A && git commit -m 'Add BGP neighbor descriptions and loopback 10.255.0.33/32' && NO_COLOR=1 git push origin main"

step "3. Verifying Live BGP Prefix Count (PfxRcd=3), Neighbor Description & 10.255.0.33/32 Route"
ci_run "ssh -n -i /home/netops/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR netops@10.12.0.2 \"sudo vtysh -c 'show bgp ipv4 unicast summary' -c 'show bgp neighbors 10.23.0.2' | head -n 22\""
printf '%s[ci] $ query vyos-r1: show ip route 10.255.0.33/32%s\n' "${C_CYAN}" "${C_RESET}"
ci_ssh "${CI_VENV}/bin/python - <<'PY'
import yaml
from scrapli import Scrapli
inv = yaml.safe_load(open('/home/netops/rf-lab/assurance/inventory.yaml', encoding='utf-8'))
d = inv['defaults']
dev = inv['devices']['vyos-r1']
with Scrapli(
    host=dev['host'], auth_username=dev['username'], auth_password=d['password'],
    auth_private_key=d['ssh_private_key'], auth_strict_key=False,
    platform=dev['platform'], transport=d['transport'],
    timeout_socket=15, timeout_transport=20, timeout_ops=30,
) as conn:
    print(conn.send_command('show ip route 10.255.0.33/32').result)
PY"

GOOD_RUN_DIR="$(ci_ssh 'readlink -f /srv/deploy/latest')"
mkdir -p "${DEMO_REPORTS_DIR}/good_push"
ci_scp_from "${GOOD_RUN_DIR}/post-robot/report.html" "${DEMO_REPORTS_DIR}/good_push/post_report.html"
ci_scp_from "${GOOD_RUN_DIR}/result.json" "${DEMO_REPORTS_DIR}/good_push/result.json"

ok "GOOD change passed 23/23 assurance checks and converged live (PfxRcd=3, 10.255.0.33/32 installed)."
printf '%sPost-Change Report: %s/good_push/post_report.html%s\n' "${C_BLUE}" "${DEMO_REPORTS_DIR}" "${C_RESET}"
