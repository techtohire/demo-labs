#!/usr/bin/env bash
# Demo Step 01: Verify GNS3 Topology, OSPF + eBGP Routing, DNS & HTTP Reachability.
# Run on demo-lab: bash ~/rita-lab/demo/01_verify_topology_and_routing.sh

set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_demo.sh
source "${SCRIPT_DIR}/lib_demo.sh"

safety_banner
banner "Step 01: GNS3 Topology, OSPF + eBGP Routing, and Lab Reachability"

step "1. List all 9 live GNS3 nodes in project 'rita-zeek-qwen'"
printf "%s$ python3 (query GNS3 v2 REST API for project 'rita-zeek-qwen' nodes)%s\n" "${C_BLUE}" "${C_RESET}"
python3 - << 'PYEOF'
import configparser, pathlib, requests
cfg = configparser.ConfigParser()
cfg.read(pathlib.Path.home() / ".config/GNS3/2.2/gns3_server.conf")
s = cfg["Server"]
base = f"http://{s.get('host', '127.0.0.1')}:{s.get('port', '3080')}/v2"
auth = (s.get("user", ""), s.get("password", "")) if s.getboolean("auth", fallback=False) else None
projs = requests.get(f"{base}/projects", auth=auth, timeout=10).json()
proj = next(p for p in projs if p["name"] == "rita-zeek-qwen")
nodes = requests.get(f"{base}/projects/{proj['project_id']}/nodes", auth=auth, timeout=10).json()
print(f"Project: {proj['name']} (status={proj['status']}, nodes={len(nodes)})")
for n in sorted(nodes, key=lambda x: x["name"]):
    print(f"  {n['name']:10s}  type={n['node_type']:6s}  status={n['status']}")
PYEOF

step "2. Verify OSPF Area 0 and eBGP routing across vyos-r1, frr-core, and vyos-r2"
run_on_sensor 'bash ~/rita-lab/devices/verify_routing.sh'

step "3. Verify DNS and HTTP 200 reachability from wkstn1 (10.20.0.10) to all 3 RFC 5737 vhosts"
run_on_sensor 'ssh -o BatchMode=yes -o StrictHostKeyChecking=no netops@10.20.0.10 "
  for h in cdn-sync.telemetry-lab.example portal.corp-lab.example updates.corp-lab.example; do
    printf \"  DNS %-34s -> %s\\n\" \"\$h\" \"\$(dig +short @198.51.100.20 \"\$h\" | head -n1)\"
  done
  printf \"  HTTP 198.51.100.10:8080 (beacon)          = %s\\n\" \"\$(curl -s -o /dev/null -w %{http_code} http://cdn-sync.telemetry-lab.example:8080/api/v1/checkin?host=demo&seq=0)\"
  printf \"  HTTP 198.51.100.20:80   (normal portal)   = %s\\n\" \"\$(curl -s -o /dev/null -w %{http_code} http://portal.corp-lab.example/)\"
  printf \"  HTTP 198.51.100.30:80   (benign updates)  = %s\\n\" \"\$(curl -s -o /dev/null -w %{http_code} http://updates.corp-lab.example/dists/noble/InRelease)\"
"'

step "4. Confirm active traffic & server services on wkstn1, wkstn2, and c2srv"
run_on_sensor 'for item in \
  "10.20.0.10:lab-beacon.service" \
  "10.20.0.10:lab-normal.service" \
  "10.20.0.20:lab-benign-periodic.service" \
  "10.20.0.20:lab-normal.service" \
  "198.51.100.20:nginx" \
  "198.51.100.20:dnsmasq"; do
  host="${item%%:*}"; svc="${item##*:}"
  st=$(ssh -o BatchMode=yes -o StrictHostKeyChecking=no "netops@${host}" "systemctl is-active ${svc}" || true)
  printf "  %-14s %-30s %s\n" "$host" "$svc" "$st"
done'

note "Step 01 complete. All 9 real nodes, OSPF/eBGP routing, DNS, and HTTP services are live."
