#!/usr/bin/env bash
# Step 01: Inspect live lab topology nodes and export running configs from real routers
# (vyos-r1, frr-core, vyos-r2) over SSH into normalized JSON (configs/live/*.json).

set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

banner "STEP 01: Live GNS3 Topology & Real Router Config Export"
cd "${LAB_DIR}"

# Show live GNS3 nodes if run on demo-lab, otherwise show local CI interface + router reachability.
if [[ -f "${HOME}/.config/GNS3/2.2/gns3_server.conf" ]] && command -v python3 >/dev/null 2>&1; then
    step "Live GNS3 nodes in project opa-conftest-qwen"
    python3 - <<'PYEOF'
import configparser, os, requests

cfg = configparser.ConfigParser()
cfg.read(os.path.expanduser("~/.config/GNS3/2.2/gns3_server.conf"))
user = cfg.get("Server", "user", fallback="gns3")
pw = cfg.get("Server", "password", fallback="")
auth = (user, pw) if pw else None
base = "http://127.0.0.1:3080/v2"

projects = requests.get(f"{base}/projects", auth=auth, timeout=5).json()
proj = next((p for p in projects if p.get("name") == "opa-conftest-qwen"), None)
if not proj:
    print("Project opa-conftest-qwen not found on local GNS3 server.")
else:
    nodes = requests.get(f"{base}/projects/{proj['project_id']}/nodes", auth=auth, timeout=5).json()
    print(f"{'NODE':<12} {'TYPE':<16} {'STATUS':<10} {'CONSOLE'}")
    print("-" * 52)
    for n in sorted(nodes, key=lambda x: x.get("name", "")):
        print(f"{n.get('name',''):<12} {n.get('node_type',''):<16} {n.get('status',''):<10} {n.get('console')}")
PYEOF
else
    step "Lab topology map & CI node management interface"
    run_cmd hostname
    run_cmd ip -brief addr show eth1
    info "Real GNS3 routers: vyos-r1 (10.20.0.1), frr-core (10.12.0.2), vyos-r2 (10.23.0.2); branch client: client1 (10.20.0.10)"
fi

step "Exporting live running configurations over SSH to normalized JSON"
if [[ -f "${HOME}/opa-lab/ci_ip.txt" ]] && [[ "$(hostname)" == "demo-lab" ]]; then
    CI_IP="$(cat "${HOME}/opa-lab/ci_ip.txt")"
    info "Delegating live router export to ci node..."
    ssh -o StrictHostKeyChecking=no "netops@${CI_IP}" "cd /home/netops/opa-lab && python3 devices/export_configs.py"
    scp -q -o StrictHostKeyChecking=no "netops@${CI_IP}:/home/netops/opa-lab/configs/live/*.json" "${LAB_DIR}/configs/live/"
else
    run_cmd python3 devices/export_configs.py
fi

step "Normalized live JSON files produced"
run_cmd ls -lh configs/live/*.json

step "Preview normalized live JSON (vyos-r1, frr-core, vyos-r2)"
for dev in vyos-r1 frr-core vyos-r2; do
    info "--- configs/live/${dev}.json ---"
    if command -v jq >/dev/null 2>&1; then
        run_cmd jq '{device, platform, role, management_ip, wan_interface, ssh, insecure_services, logging, ntp, bgp, firewall}' "configs/live/${dev}.json"
    else
        run_cmd cat "configs/live/${dev}.json"
    fi
done

ok "Live router configurations exported from real devices to configs/live/*.json."
