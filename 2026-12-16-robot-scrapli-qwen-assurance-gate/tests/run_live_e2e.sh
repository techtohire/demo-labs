#!/usr/bin/env bash
# End-to-end live verification harness for the Robot Framework + Scrapli + local LLM
# network assurance gate. Run inside `demo-lab` (`~/rf-lab`).
#
# Executes Tests 1 through 6 LIVE against `ci` and the real GNS3 routers:
#   Test 1: Linter negative checks + real unguided vs libdoc-guided LLM evaluation
#   Test 2: Baseline live Robot Framework assurance run (23/23 PASS)
#   Test 3: CI Pipeline Push #1 (GOOD change: BGP description + 10.255.0.33/32)
#   Test 4: CI Pipeline Push #2 (BROKEN change -> Robot FAIL -> LLM explain -> Auto-rollback -> 23/23 PASS)
#   Test 5: CI Pipeline Push #3 (FIXED change -> 23/23 PASS)
#   Test 6: Manual rollback to baseline (PfxRcd=2), clean CI repo reset (--force), GNS3 & RAM check
#
# Security: NEVER prints, echoes, or logs `.env` LLM_BASE_URL or LLM_API_KEY.
set -euo pipefail

export NO_COLOR=1
export PYTHONUNBUFFERED=1

LAB_DIR="${RF_LAB_DIR:-$HOME/rf-lab}"
CI_IP_FILE="${LAB_DIR}/ci_ip.txt"
SSH_KEY="${HOME}/.ssh/id_ed25519"
RESULTS_DIR="${LAB_DIR}/tests/results"
CI_LAB_DIR="/home/netops/rf-lab"
CI_VENV="${CI_LAB_DIR}/.venv"
CI_WORK="/home/netops/netops-work"
CI_RESULTS="/tmp/rf-e2e-results"

if [[ ! -f "${CI_IP_FILE}" ]]; then
    echo "ERROR: ${CI_IP_FILE} not found." >&2
    exit 1
fi
CI_IP="$(tr -d ' \r\n' < "${CI_IP_FILE}")"

SSH_OPTS=(-i "${SSH_KEY}" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o BatchMode=yes)

ci_ssh() {
    ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" "$@"
}

ci_scp_from() {
    scp -r "${SSH_OPTS[@]}" "netops@${CI_IP}:$1" "$2"
}

ci_scp_to() {
    scp "${SSH_OPTS[@]}" "$1" "netops@${CI_IP}:$2"
}

echo "========================================================================"
echo "LIVE E2E VERIFICATION SUITE (demo-lab -> ci=${CI_IP} -> GNS3 routers)"
echo "Started UTC: $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo "========================================================================"

rm -rf "${RESULTS_DIR}"
mkdir -p \
    "${RESULTS_DIR}/baseline" \
    "${RESULTS_DIR}/good_push" \
    "${RESULTS_DIR}/broken_push" \
    "${RESULTS_DIR}/fixed_push" \
    "${RESULTS_DIR}/rollback_baseline"

ci_ssh "mkdir -p ${CI_LAB_DIR}/tests ${CI_RESULTS}"
ci_scp_to "${LAB_DIR}/tests/test_linter_and_llm.py" "${CI_LAB_DIR}/tests/test_linter_and_llm.py"
ci_ssh "chmod +x ${CI_LAB_DIR}/tests/test_linter_and_llm.py"

# ----------------------------------------------------------------------------
# TEST 1: Tooling-as-Judge & Honest LLM Evaluation
# ----------------------------------------------------------------------------
echo ""
echo "========================================================================"
echo "TEST 1: Tooling-as-Judge (linter + --dryrun) & Honest LLM Evaluation"
echo "========================================================================"
ci_ssh "${CI_VENV}/bin/python ${CI_LAB_DIR}/tests/test_linter_and_llm.py --results-dir ${CI_RESULTS}/test1 --scratch-dir /tmp/rf-test1-scratch" \
    2>&1 | tee "${RESULTS_DIR}/01_suitegen_and_linter.log"

ci_ssh "tar -C ${CI_RESULTS}/test1 -cf - ." | tar -C "${RESULTS_DIR}" -xf -

# ----------------------------------------------------------------------------
# TEST 2: Baseline Live Robot Assurance Run (23/23 PASS)
# ----------------------------------------------------------------------------
echo ""
echo "========================================================================"
echo "TEST 2: Baseline Live Robot Framework Assurance Run"
echo "========================================================================"
ci_ssh "rm -rf /tmp/rf-baseline && ${CI_VENV}/bin/robot --consolecolors off --consolewidth 100 --pythonpath ${CI_LAB_DIR}/assurance --outputdir /tmp/rf-baseline ${CI_LAB_DIR}/assurance/suites" \
    2>&1 | tee "${RESULTS_DIR}/baseline/02_baseline_robot.log"

for f in output.xml report.html log.html; do
    ci_scp_from "/tmp/rf-baseline/${f}" "${RESULTS_DIR}/baseline/${f}"
done

# ----------------------------------------------------------------------------
# TEST 3: CI Pipeline Push #1 (GOOD change)
# ----------------------------------------------------------------------------
echo ""
echo "========================================================================"
echo "TEST 3: CI Pipeline Push #1 (GOOD change)"
echo "========================================================================"
ci_ssh "bash -s" <<'EOF' 2>&1 | tee "${RESULTS_DIR}/good_push/03_good_push.log"
set -euo pipefail
export NO_COLOR=1
cd /home/netops/netops-work
git checkout main >/dev/null 2>&1
cp /home/netops/rf-lab/devices/changes/good/vyos-r1.set devices/vyos-r1.set
cp /home/netops/rf-lab/devices/changes/good/vyos-r2.set devices/vyos-r2.set
cp -a /home/netops/rf-lab/devices/changes/good/frr-core/. devices/frr-core/
git status -s
git add -A
git commit -m "Add BGP neighbor descriptions and loopback 10.255.0.33/32"
git push origin main
echo "=== LATEST RUN DIR ==="
readlink -f /srv/deploy/latest
EOF

GOOD_RUN_DIR="$(ci_ssh 'readlink -f /srv/deploy/latest')"
echo "Captured GOOD run_dir: ${GOOD_RUN_DIR}"
mkdir -p "${RESULTS_DIR}/good_push/pre-robot" "${RESULTS_DIR}/good_push/post-robot"
ci_scp_from "${GOOD_RUN_DIR}/result.json" "${RESULTS_DIR}/good_push/result.json"
ci_scp_from "${GOOD_RUN_DIR}/change.diff" "${RESULTS_DIR}/good_push/change.diff"
ci_scp_from "${GOOD_RUN_DIR}/pre-robot/output.xml" "${RESULTS_DIR}/good_push/pre-robot/output.xml"
for f in output.xml report.html log.html; do
    ci_scp_from "${GOOD_RUN_DIR}/post-robot/${f}" "${RESULTS_DIR}/good_push/post-robot/${f}"
done

echo "--- Live router state after GOOD push ---"
ci_ssh "bash -s" <<'EOF' 2>&1 | tee "${RESULTS_DIR}/good_push/live_router_checks.log"
set -euo pipefail
echo "=== frr-core: show bgp ipv4 unicast summary ==="
ssh -n -i /home/netops/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR netops@10.12.0.2 "sudo vtysh -c 'show bgp ipv4 unicast summary'"
echo ""
echo "=== frr-core: show bgp neighbors 10.23.0.2 | head -n 15 ==="
ssh -n -i /home/netops/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR netops@10.12.0.2 "sudo vtysh -c 'show bgp neighbors 10.23.0.2' | head -n 15"
echo ""
echo "=== vyos-r1: show ip route 10.255.0.33/32 ==="
/home/netops/rf-lab/.venv/bin/python - <<'PY'
import yaml
from scrapli import Scrapli
inv = yaml.safe_load(open("/home/netops/rf-lab/assurance/inventory.yaml", encoding="utf-8"))
d = inv["defaults"]
dev = inv["devices"]["vyos-r1"]
with Scrapli(
    host=dev["host"],
    auth_username=dev["username"],
    auth_password=d["password"],
    auth_private_key=d["ssh_private_key"],
    auth_strict_key=False,
    platform=dev["platform"],
    transport=d["transport"],
    timeout_socket=15,
    timeout_transport=20,
    timeout_ops=30,
) as conn:
    r = conn.send_command("show ip route 10.255.0.33/32")
    print(r.result)
PY
EOF

# ----------------------------------------------------------------------------
# TEST 4: CI Pipeline Push #2 (BROKEN -> Catch -> LLM Explain -> Auto-Rollback -> Green Re-Run)
# ----------------------------------------------------------------------------
echo ""
echo "========================================================================"
echo "TEST 4: CI Pipeline Push #2 (BROKEN -> Catch -> LLM Explain -> Auto-Rollback)"
echo "========================================================================"
ci_ssh "bash -s" <<'EOF' 2>&1 | tee "${RESULTS_DIR}/broken_push/04_broken_push.log"
set -euo pipefail
export NO_COLOR=1
cd /home/netops/netops-work
cp /home/netops/rf-lab/devices/changes/broken/vyos-r1.set devices/vyos-r1.set
cp /home/netops/rf-lab/devices/changes/broken/vyos-r2.set devices/vyos-r2.set
cp -a /home/netops/rf-lab/devices/changes/broken/frr-core/. devices/frr-core/
git status -s
git add -A
git commit -m "Add strict WAN input rules on vyos-r2"
set +e
git push origin main
PUSH_RC=$?
set -e
echo "=== GIT PUSH EXIT CODE: ${PUSH_RC} ==="
echo "=== LATEST RUN DIR ==="
readlink -f /srv/deploy/latest
echo "=== LAST GOOD REV ==="
cat /srv/deploy/last_good_rev
EOF

BROKEN_RUN_DIR="$(ci_ssh 'readlink -f /srv/deploy/latest')"
echo "Captured BROKEN run_dir: ${BROKEN_RUN_DIR}"
mkdir -p "${RESULTS_DIR}/broken_push/post-robot" "${RESULTS_DIR}/broken_push/rollback-robot"
for f in result.json change.diff llm_explanation.md llm_explanation.json; do
    ci_scp_from "${BROKEN_RUN_DIR}/${f}" "${RESULTS_DIR}/broken_push/${f}"
done
for f in output.xml report.html log.html; do
    ci_scp_from "${BROKEN_RUN_DIR}/post-robot/${f}" "${RESULTS_DIR}/broken_push/post-robot/${f}"
    ci_scp_from "${BROKEN_RUN_DIR}/rollback-robot/${f}" "${RESULTS_DIR}/broken_push/rollback-robot/${f}"
done

# ----------------------------------------------------------------------------
# TEST 5: CI Pipeline Push #3 (FIXED change)
# ----------------------------------------------------------------------------
echo ""
echo "========================================================================"
echo "TEST 5: CI Pipeline Push #3 (FIXED change)"
echo "========================================================================"
ci_ssh "bash -s" <<'EOF' 2>&1 | tee "${RESULTS_DIR}/fixed_push/05_fixed_push.log"
set -euo pipefail
export NO_COLOR=1
cd /home/netops/netops-work
cp /home/netops/rf-lab/devices/changes/fixed/vyos-r1.set devices/vyos-r1.set
cp /home/netops/rf-lab/devices/changes/fixed/vyos-r2.set devices/vyos-r2.set
cp -a /home/netops/rf-lab/devices/changes/fixed/frr-core/. devices/frr-core/
git status -s
git add -A
git commit -m "Fix vyos-r2 input firewall to allow BGP from frr-core"
git push origin main
echo "=== LATEST RUN DIR ==="
readlink -f /srv/deploy/latest
echo "=== LAST GOOD REV ==="
cat /srv/deploy/last_good_rev
EOF

FIXED_RUN_DIR="$(ci_ssh 'readlink -f /srv/deploy/latest')"
echo "Captured FIXED run_dir: ${FIXED_RUN_DIR}"
mkdir -p "${RESULTS_DIR}/fixed_push/post-robot"
ci_scp_from "${FIXED_RUN_DIR}/result.json" "${RESULTS_DIR}/fixed_push/result.json"
ci_scp_from "${FIXED_RUN_DIR}/change.diff" "${RESULTS_DIR}/fixed_push/change.diff"
for f in output.xml report.html log.html; do
    ci_scp_from "${FIXED_RUN_DIR}/post-robot/${f}" "${RESULTS_DIR}/fixed_push/post-robot/${f}"
done

# ----------------------------------------------------------------------------
# TEST 6: Manual Rollback to Baseline + Clean CI Repo Re-seed + Health Check
# ----------------------------------------------------------------------------
echo ""
echo "========================================================================"
echo "TEST 6: Manual Rollback to Baseline + Re-seed Clean CI State + Health Check"
echo "========================================================================"
ci_ssh "bash -s" <<'EOF' 2>&1 | tee "${RESULTS_DIR}/rollback_baseline/06_rollback_and_reset.log"
set -euo pipefail
export NO_COLOR=1
echo "=== Step 6A: Manual rollback to baseline ==="
/home/netops/rf-lab/.venv/bin/python /home/netops/rf-lab/devices/rollback.py --target baseline

echo ""
echo "=== Step 6B: Robot assurance run after baseline rollback ==="
rm -rf /tmp/rf-post-rollback
/home/netops/rf-lab/.venv/bin/robot --consolecolors off --consolewidth 100 \
    --pythonpath /home/netops/rf-lab/assurance \
    --outputdir /tmp/rf-post-rollback \
    /home/netops/rf-lab/assurance/suites

echo ""
echo "=== Step 6C: Verify 10.255.0.33/32 removed and frr-core PfxRcd=2 ==="
echo "--- frr-core: show bgp ipv4 unicast summary ---"
ssh -n -i /home/netops/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR netops@10.12.0.2 "sudo vtysh -c 'show bgp ipv4 unicast summary'"
echo "--- vyos-r1: show ip route 10.255.0.33/32 ---"
/home/netops/rf-lab/.venv/bin/python - <<'PY'
import yaml
from scrapli import Scrapli
inv = yaml.safe_load(open("/home/netops/rf-lab/assurance/inventory.yaml", encoding="utf-8"))
d = inv["defaults"]
dev = inv["devices"]["vyos-r1"]
with Scrapli(
    host=dev["host"],
    auth_username=dev["username"],
    auth_password=d["password"],
    auth_private_key=d["ssh_private_key"],
    auth_strict_key=False,
    platform=dev["platform"],
    transport=d["transport"],
    timeout_socket=15,
    timeout_transport=20,
    timeout_ops=30,
) as conn:
    r = conn.send_command("show ip route 10.255.0.33/32")
    print(r.result or "(no route)")
PY

echo ""
echo "=== Step 6D: Re-seed CI bare repo and working tree cleanly (--force) ==="
/home/netops/rf-lab/ci/setup_ci_repo.sh --force
EOF

for f in output.xml report.html log.html; do
    ci_scp_from "/tmp/rf-post-rollback/${f}" "${RESULTS_DIR}/rollback_baseline/${f}"
done

# ----------------------------------------------------------------------------
# Step 6E: Verify GNS3 nodes (all 8 running) and guest RAM usage
# ----------------------------------------------------------------------------
echo ""
echo "=== Step 6E: GNS3 Node Status & Guest RAM Usage ==="
{
    echo "=== free -h (demo-lab) ==="
    free -h
    echo ""
    echo "=== GNS3 Projects and Nodes ==="
    python3 - <<'PY'
import base64, configparser, json, urllib.request
from pathlib import Path

cfg = configparser.ConfigParser()
cfg.read(Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.conf")
host = cfg.get("Server", "host", fallback="127.0.0.1")
if host == "localhost":
    host = "127.0.0.1"
port = cfg.get("Server", "port", fallback="3080")
user = cfg.get("Server", "user", fallback="admin")
pw = cfg.get("Server", "password", fallback="")
token = base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
headers = {"Authorization": f"Basic {token}"} if pw else {}

def get_json(path):
    req = urllib.request.Request(f"http://{host}:{port}{path}", headers=headers)
    return json.loads(urllib.request.urlopen(req, timeout=10).read())

projects = get_json("/v2/projects")
for p in projects:
    pid = p["project_id"]
    print(f"Project: {p['name']} ({pid}) status={p['status']}")
    if p.get("status") != "opened":
        continue
    nodes = get_json(f"/v2/projects/{pid}/nodes")
    started = sum(1 for n in nodes if n.get("status") == "started")
    print(f"Nodes: {started}/{len(nodes)} started")
    for n in sorted(nodes, key=lambda x: x.get("name", "")):
        print(f"  - {n.get('name')} ({n.get('node_type')}): {n.get('status', 'unknown')}")
PY
} 2>&1 | tee "${RESULTS_DIR}/rollback_baseline/gns3_and_ram.log"

# ----------------------------------------------------------------------------
# Redaction Audit: ensure ZERO .env secrets/URLs/hostnames appear in results/
# ----------------------------------------------------------------------------
echo ""
echo "=== Secret Redaction Audit on ${RESULTS_DIR} ==="
python3 - "${LAB_DIR}/.env" "${RESULTS_DIR}" <<'PY'
import sys
from pathlib import Path
from urllib.parse import urlparse

env_path = Path(sys.argv[1])
results_dir = Path(sys.argv[2])

tokens = set()
if env_path.is_file():
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k in ("LLM_BASE_URL", "LLM_API_KEY") and len(v) >= 6:
            tokens.add(v)
            if k == "LLM_BASE_URL":
                p = urlparse(v)
                if p.netloc and len(p.netloc) >= 6:
                    tokens.add(p.netloc)
                if p.hostname and len(p.hostname) >= 6:
                    tokens.add(p.hostname)

leaks = []
checked = 0
for path in sorted(results_dir.rglob("*")):
    if not path.is_file():
        continue
    checked += 1
    data = path.read_text(encoding="utf-8", errors="ignore")
    for tok in tokens:
        if tok in data:
            leaks.append(str(path))
            break

if leaks:
    print(f"REDACTION AUDIT FAILED: secret token found in {len(leaks)} file(s): {leaks}", file=sys.stderr)
    sys.exit(1)
print(f"REDACTION AUDIT PASS: checked {checked} file(s), 0 secret/URL leaks detected.")
PY

echo ""
echo "========================================================================"
echo "ALL 6 LIVE E2E TESTS COMPLETED SUCCESSFULLY"
echo "Finished UTC: $(date -u '+%Y-%m-%dT%H:%M:%SZ')"
echo "Artifacts: ${RESULTS_DIR}"
echo "========================================================================"
