#!/usr/bin/env bash
# Demo 01: Show live GNS3 topology, routing/SSH state, plain-English intents, and libdoc catalog.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=00_common.sh
source "${SCRIPT_DIR}/00_common.sh"
require_ci_ip

banner "DEMO 01: Real GNS3 Topology, Plain-English Intents & Scrapli Keyword Catalog"

step "1. Live GNS3 Project Status (robot-scrapli-qwen-assurance) & Guest RAM"
printf '%s$ python3 <query GNS3 v2 API for robot-scrapli-qwen-assurance>%s\n' "${C_CYAN}" "${C_RESET}"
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

for p in get_json("/v2/projects"):
    if p.get("name") != "robot-scrapli-qwen-assurance":
        continue
    nodes = get_json(f"/v2/projects/{p['project_id']}/nodes")
    started = sum(1 for n in nodes if n.get("status") == "started")
    print(f"Project: {p['name']} | status={p['status']} | nodes={started}/{len(nodes)} started")
    for n in sorted(nodes, key=lambda x: x.get("name", "")):
        print(f"  - {n['name']:10s} ({n['node_type']:15s}): {n['status']}")
PY

run_cmd free -h

step "2. Live OSPF, eBGP & Management-Only SSH State on Real Routers"
ci_run "ssh -n -i /home/netops/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR netops@10.12.0.2 \"sudo vtysh -c 'show ip ospf neighbor' -c 'show bgp ipv4 unicast summary'\""
ci_run "ssh -n -i /home/netops/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR netops@10.12.0.2 \"ss -ltn '( sport = :22 )'\""

step "3. Plain-English Network Intents (docs/intents.md)"
run_cmd cat "${LAB_DIR}/docs/intents.md"

step "4. Authoritative Scrapli Keyword Catalog (libdoc from assurance/NetKeywords.py)"
ci_run "${CI_VENV}/bin/python -c \"import sys; sys.path.insert(0, '${CI_LAB_DIR}/assurance'); from linter import load_keyword_specs, format_keyword_spec_for_llm; print(format_keyword_spec_for_llm(load_keyword_specs()))\""

ok "Topology, live control plane, intents, and libdoc keyword catalog verified."
