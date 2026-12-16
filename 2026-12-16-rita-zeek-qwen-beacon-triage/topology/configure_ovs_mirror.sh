#!/usr/bin/env bash
set -euo pipefail

# Configure a real Open vSwitch SPAN mirror on the GNS3 ovs-br1 Docker appliance.
# Mirrors wkstn1 (eth1) and wkstn2 (eth2) ingress+egress to sensor SPAN port (eth4),
# excluding sensor management port (eth3).

PROJECT_NAME="${GNS3_PROJECT_NAME:-rita-zeek-qwen}"
OVS_NODE_NAME="${OVS_NODE_NAME:-ovs-br1}"
OVS_BRIDGE="${OVS_BRIDGE:-br0}"
MIRROR_NAME="${MIRROR_NAME:-zeek-span}"

find_ovs_container_id() {
    python3 - "$PROJECT_NAME" "$OVS_NODE_NAME" <<'PY'
import configparser
import sys
from pathlib import Path
import requests

proj_name, node_name = sys.argv[1], sys.argv[2]
cfg = configparser.ConfigParser()
cfg.read(Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.conf")
host = cfg.get("Server", "host", fallback="127.0.0.1")
if host == "localhost":
    host = "127.0.0.1"
port = cfg.get("Server", "port", fallback="3080")
user = cfg.get("Server", "user", fallback="admin")
pw = cfg.get("Server", "password", fallback="")
base = f"http://{host}:{port}/v2"
s = requests.Session()
s.auth = (user, pw)
projects = s.get(f"{base}/projects", timeout=10).json()
proj = next((p for p in projects if p["name"] == proj_name), None)
if not proj:
    sys.exit(1)
nodes = s.get(f"{base}/projects/{proj['project_id']}/nodes", timeout=10).json()
node = next((n for n in nodes if n["name"] == node_name), None)
if not node:
    sys.exit(1)
cid = node.get("properties", {}).get("container_id", "")
if not cid:
    sys.exit(1)
print(cid)
PY
}

CID="$(find_ovs_container_id || true)"
if [ -z "$CID" ]; then
    CID="$(docker ps --filter ancestor=gns3/openvswitch:latest --format '{{.ID}}' | head -n1)"
fi

if [ -z "$CID" ]; then
    echo "ERROR: Could not locate running ${OVS_NODE_NAME} container." >&2
    exit 1
fi

echo "Configuring OVS mirror '${MIRROR_NAME}' on ${OVS_NODE_NAME} (container ${CID:0:12}, bridge ${OVS_BRIDGE})..."

# Wait briefly for OVS daemon and ports inside container
for _ in $(seq 1 15); do
    if docker exec "$CID" ovs-vsctl port-to-br eth4 >/dev/null 2>&1; then
        break
    fi
    sleep 1
done

# Idempotently replace bridge mirrors
docker exec "$CID" ovs-vsctl clear bridge "$OVS_BRIDGE" mirrors

docker exec "$CID" ovs-vsctl \
    -- --id=@p1 get port eth1 \
    -- --id=@p2 get port eth2 \
    -- --id=@out get port eth4 \
    -- --id=@m create mirror name="${MIRROR_NAME}" \
        select-src-port=@p1,@p2 \
        select-dst-port=@p1,@p2 \
        output-port=@out \
    -- set bridge "$OVS_BRIDGE" mirrors=@m

echo "=== OVS Mirror Configuration ==="
docker exec "$CID" ovs-vsctl list mirror
echo "=== OVS Bridge State ==="
docker exec "$CID" ovs-vsctl show
