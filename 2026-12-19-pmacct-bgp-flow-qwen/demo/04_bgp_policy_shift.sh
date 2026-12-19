#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="${HOME}/pmacct-bgp-flow-qwen"
NODES_JSON="${REPO_DIR}/data/gns3_nodes.json"
DB_PATH="${REPO_DIR}/data/bgp_flows.db"
EDGE=$(jq -r '.nodes["edge-rtr"].container_id' "$NODES_JSON")

echo "================================================================"
echo " DEMO 04: Live BGP Policy Shift (AS-Path Prepend + Community + LP)"
echo "================================================================"

# Ensure post-shift flows land in a strictly newer 1m sql_history bucket than the latest baseline 203.0.113.0/24 row
LAST_BASE_MIN=$(sqlite3 "$DB_PATH" "SELECT COALESCE(MAX(stamp_inserted), '') FROM v_bgp_flows WHERE net_dst='203.0.113.0/24' AND comms='65003:200';")
NOW_MIN=$(date -u +"%Y-%m-%d %H:%M:00")
if [[ -n "$LAST_BASE_MIN" && "$NOW_MIN" == "$LAST_BASE_MIN" ]]; then
  SEC=$(date -u +%S)
  WAIT_SEC=$(( 62 - 10#$SEC ))
  echo "[*] Waiting ${WAIT_SEC}s for next 1-minute sql_history bucket so baseline and post-shift timestamps stay cleanly separated..."
  sleep "$WAIT_SEC"
fi

echo "--- Step 1: Apply live BGP policy shift on peer-as65003 + edge-rtr ---"
"${REPO_DIR}/scripts/bgp_policy_shift.sh" apply
sleep 3

echo ""
echo "--- Step 2: Verify updated BGP table on edge-rtr ---"
docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast"

echo ""
echo "--- Step 3: Drive fresh live traffic to both prefixes post-shift ---"
"${REPO_DIR}/scripts/generate_traffic.sh"

echo ""
echo "--- Step 4: Waiting 22s for softflowd NetFlow v9 export + nfacctd SQLite3 flush ---"
sleep 22

echo ""
echo "--- BEFORE vs. AFTER Policy Shift Rows for 203.0.113.0/24 (AS 65003) ---"
sqlite3 -header -column "$DB_PATH" "
SELECT
  CASE
    WHEN comms = '65003:200' THEN 'BASELINE'
    WHEN comms = '65003:299' THEN 'POST-SHIFT'
    ELSE 'OTHER'
  END AS phase,
  as_src, as_dst, as_path, comms, local_pref, med, peer_ip_src,
  net_dst, packets, bytes, stamp_inserted
FROM v_bgp_flows
WHERE net_dst = '203.0.113.0/24'
ORDER BY stamp_inserted ASC, comms ASC;
"

BASE_CNT=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM v_bgp_flows WHERE net_dst='203.0.113.0/24' AND as_path='65003' AND comms='65003:200' AND local_pref=100;")
SHIFT_CNT=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM v_bgp_flows WHERE net_dst='203.0.113.0/24' AND as_path='65003 65003 65003' AND comms='65003:299' AND local_pref=80;")

if [[ "$BASE_CNT" -lt 1 || "$SHIFT_CNT" -lt 1 ]]; then
  echo "FAIL: Expected both baseline (count=${BASE_CNT}) and post-shift (count=${SHIFT_CNT}) rows for 203.0.113.0/24" >&2
  exit 1
fi

echo ""
echo "[PASS] DEMO 04 complete: Both BASELINE (${BASE_CNT} bucket(s)) and POST-SHIFT (${SHIFT_CNT} bucket(s)) rows verified in SQLite3!"
echo "       (Post-shift BGP policy left active for demo/05 and the live dashboard.)"
