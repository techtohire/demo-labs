#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="${HOME}/pmacct-bgp-flow-qwen"
NODES_JSON="${REPO_DIR}/data/gns3_nodes.json"

echo "================================================================"
echo " DEMO 01: Verify GNS3 Multi-AS Topology, FRR BGP & Connectivity"
echo "================================================================"

python3 - <<'PYEOF'
import configparser, os, sys, requests

cfg = configparser.ConfigParser()
cfg.read(os.path.expanduser("~/.config/GNS3/2.2/gns3_server.conf"))
base = f"{cfg.get('Server','protocol',fallback='http')}://{cfg['Server']['host']}:{cfg['Server']['port']}"
auth = (cfg["Server"]["user"], cfg["Server"]["password"]) if cfg.getboolean("Server", "auth", fallback=False) else None

ver = requests.get(f"{base}/v2/version", auth=auth, timeout=5).json()
print(f"GNS3 Server: {ver['version']}")

projects = requests.get(f"{base}/v2/projects", auth=auth, timeout=5).json()
proj = next((p for p in projects if p["name"] == "pmacct-bgp-flow-qwen"), None)
if not proj or proj["status"] != "opened":
    print("FAIL: GNS3 project pmacct-bgp-flow-qwen is not opened", file=sys.stderr)
    sys.exit(1)

nodes = requests.get(f"{base}/v2/projects/{proj['project_id']}/nodes", auth=auth, timeout=5).json()
links = requests.get(f"{base}/v2/projects/{proj['project_id']}/links", auth=auth, timeout=5).json()
print(f"Project: {proj['name']} ({proj['project_id']}) | Nodes: {len(nodes)} | Links: {len(links)}")

expected = {"client", "edge-rtr", "peer-as65002", "peer-as65003", "collector"}
found = {}
for n in sorted(nodes, key=lambda x: x["name"]):
    found[n["name"]] = n["status"]
    cid = n.get("properties", {}).get("container_id", "")[:12]
    print(f"  - {n['name']:14s} status={n['status']:8s} coords=({n['x']:4d},{n['y']:4d}) container={cid}")

missing = expected - set(found)
stopped = [k for k, v in found.items() if v != "started"]
if missing or stopped:
    print(f"FAIL: missing={missing} stopped={stopped}", file=sys.stderr)
    sys.exit(1)
PYEOF

EDGE=$(jq -r '.nodes["edge-rtr"].container_id' "$NODES_JSON")
CLI=$(jq -r '.nodes["client"].container_id' "$NODES_JSON")

echo ""
echo "--- FRR BGP Summary on edge-rtr (AS 65001) ---"
docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast summary"

EST_COUNT=$(docker exec "$EDGE" vtysh -c "show ip bgp summary json" | jq '[.ipv4Unicast.peers[] | select(.state=="Established")] | length')
if [[ "$EST_COUNT" -ne 3 ]]; then
  echo "FAIL: Expected 3 Established BGP sessions on edge-rtr, got ${EST_COUNT}" >&2
  exit 1
fi
echo "[PASS] All 3 BGP sessions (eBGP AS65002, eBGP AS65003, iBGP collector AS65001) are Established."

echo ""
echo "--- FRR BGP Table on edge-rtr ---"
docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast"

echo ""
echo "--- Detailed BGP Prefix Attributes (198.51.100.0/24 & 203.0.113.0/24) ---"
R2=$(docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast 198.51.100.0/24")
R3=$(docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast 203.0.113.0/24")
echo "$R2"
echo "$R3"

grep -q "Community: 65002:100" <<< "$R2" || { echo "FAIL: Missing community 65002:100 on 198.51.100.0/24" >&2; exit 1; }
grep -qE "Community: 65003:(200|299)" <<< "$R3" || { echo "FAIL: Missing community 65003:200/299 on 203.0.113.0/24" >&2; exit 1; }

echo ""
echo "--- End-to-End Ping from client (10.10.1.10) ---"
docker exec "$CLI" ping -c 3 -W 2 198.51.100.10
docker exec "$CLI" ping -c 3 -W 2 203.0.113.20

echo ""
echo "[PASS] DEMO 01 complete: 5 GNS3 nodes running, 3 FRR BGP sessions Established, end-to-end forwarding verified."
