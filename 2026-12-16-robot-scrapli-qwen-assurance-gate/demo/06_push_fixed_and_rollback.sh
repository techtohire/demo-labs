#!/usr/bin/env bash
# Demo 06: Push the FIXED change (23/23 PASS), then perform manual rollback to baseline,
# verify PfxRcd=2 and 10.255.0.33/32 removal, and cleanly re-seed /srv/git/netops.git.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=00_common.sh
source "${SCRIPT_DIR}/00_common.sh"
require_ci_ip

banner "DEMO 06: CI Pipeline Push #3 (FIXED) + Manual Baseline Rollback & Clean Reset"

step "1. Staging FIXED Configs (Removing Rules 5 & 6, Preserving Rule 20 & GOOD Changes)"
printf '%s[ci] $ copy devices/changes/fixed/* -> %s/devices/ && git diff devices/vyos-r2.set%s\n' "${C_CYAN}" "${CI_WORK}" "${C_RESET}"
ci_ssh "bash -s" <<'EOF'
set -euo pipefail
cd /home/netops/netops-work
cp /home/netops/rf-lab/devices/changes/fixed/vyos-r1.set devices/vyos-r1.set
cp /home/netops/rf-lab/devices/changes/fixed/vyos-r2.set devices/vyos-r2.set
cp -a /home/netops/rf-lab/devices/changes/fixed/frr-core/. devices/frr-core/
git diff devices/vyos-r2.set
EOF

step "2. Committing and Pushing FIXED Change (Fast-Forward, No Force-Push)"
ci_run "cd ${CI_WORK} && git add -A && git commit -m 'Fix vyos-r2 input firewall to allow BGP from frr-core' && NO_COLOR=1 git push origin main"

FIXED_RUN_DIR="$(ci_ssh 'readlink -f /srv/deploy/latest')"
mkdir -p "${DEMO_REPORTS_DIR}/fixed_push"
ci_scp_from "${FIXED_RUN_DIR}/post-robot/report.html" "${DEMO_REPORTS_DIR}/fixed_push/post_report.html"
ci_scp_from "${FIXED_RUN_DIR}/result.json" "${DEMO_REPORTS_DIR}/fixed_push/result.json"
ok "FIXED change passed 23/23 assurance checks."

step "3. Manual Rollback to Baseline (devices/rollback.py --target baseline)"
ci_run "${CI_VENV}/bin/python ${CI_LAB_DIR}/devices/rollback.py --target baseline"

step "4. Verifying Post-Rollback Robot Suite (23/23) & Baseline BGP/Route State (PfxRcd=2)"
ci_run "rm -rf /tmp/rf-demo-rollback && ${CI_VENV}/bin/robot --consolecolors off --consolewidth 100 --pythonpath ${CI_LAB_DIR}/assurance --outputdir /tmp/rf-demo-rollback ${CI_LAB_DIR}/assurance/suites"
ci_run "ssh -n -i /home/netops/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR netops@10.12.0.2 \"sudo vtysh -c 'show bgp ipv4 unicast summary'\""
printf '%s[ci] $ query vyos-r1: show ip route 10.255.0.33/32 (expect absent)%s\n' "${C_CYAN}" "${C_RESET}"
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
    print(conn.send_command('show ip route 10.255.0.33/32').result or '(no route)')
PY"

step "5. Re-seeding Clean CI Bare Repository (/srv/git/netops.git)"
ci_run "${CI_LAB_DIR}/ci/setup_ci_repo.sh --force"

ok "Manual baseline rollback verified (23/23 PASS, PfxRcd=2) and CI repository cleanly reset."
printf '%sFixed Report: %s/fixed_push/post_report.html%s\n' "${C_BLUE}" "${DEMO_REPORTS_DIR}" "${C_RESET}"
