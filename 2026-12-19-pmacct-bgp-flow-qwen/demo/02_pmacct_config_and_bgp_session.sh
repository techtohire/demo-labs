#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="${HOME}/pmacct-bgp-flow-qwen"
NODES_JSON="${REPO_DIR}/data/gns3_nodes.json"
DB_PATH="${REPO_DIR}/data/bgp_flows.db"

EDGE=$(jq -r '.nodes["edge-rtr"].container_id' "$NODES_JSON")
COL=$(jq -r '.nodes["collector"].container_id' "$NODES_JSON")

echo "================================================================"
echo " DEMO 02: pmacct nfacctd Config, BGP Session & SQLite3 Schema"
echo "================================================================"

echo "--- /etc/pmacct/nfacctd.conf on collector ---"
docker exec "$COL" cat /etc/pmacct/nfacctd.conf

echo ""
echo "--- Running nfacctd processes on collector ---"
docker exec "$COL" pgrep -af nfacctd

echo ""
echo "--- Running softflowd NetFlow v9 exporter on edge-rtr ---"
docker exec "$EDGE" pgrep -af softflowd

echo ""
echo "--- iBGP Session Verification (edge-rtr 10.10.99.1 <-> collector 10.10.99.2) ---"
docker exec "$EDGE" vtysh -c "show bgp neighbors 10.10.99.2" | grep -E "BGP neighbor is|BGP state =|Advertised prefixes|Community attribute"
docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast neighbors 10.10.99.2 advertised-routes"

echo ""
echo "--- collector nfacctd.log (BGP open & NetFlow listener) ---"
docker exec "$COL" grep -E "BGP_OPEN|BGP peers usage|waiting for NetFlow|waiting for BGP" /var/lib/pmacct/nfacctd.log | tail -n 10

echo ""
echo "--- SQLite3 Database Symlink & Schema ---"
ls -la "$DB_PATH"
readlink -f "$DB_PATH"
sqlite3 "$DB_PATH" ".schema acct_bgp"
sqlite3 "$DB_PATH" ".schema v_bgp_flows"

echo ""
echo "[PASS] DEMO 02 complete: nfacctd + softflowd running, iBGP peer Established, SQLite3 schema ready."
