#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="${HOME}/pmacct-bgp-flow-qwen"
DB_PATH="${REPO_DIR}/data/bgp_flows.db"

echo "================================================================"
echo " DEMO 03: Live Differentiated Traffic & pmacct BGP Enrichment"
echo "================================================================"

echo "--- Step 1: Ensure baseline BGP policy (203.0.113.0/24 -> 65003:200, LP 100) ---"
"${REPO_DIR}/scripts/bgp_policy_shift.sh" revert
sleep 3

echo ""
echo "--- Step 2: Drive real differentiated TCP/UDP/ICMP traffic from client ---"
"${REPO_DIR}/scripts/generate_traffic.sh"

echo ""
echo "--- Step 3: Waiting 22s for softflowd NetFlow v9 export + nfacctd SQLite3 flush ---"
sleep 22

echo ""
echo "--- Per-Destination-AS Aggregated Traffic (v_bgp_flows) ---"
sqlite3 -header -column "$DB_PATH" "
SELECT
  as_dst,
  COUNT(*) AS buckets,
  SUM(packets) AS total_packets,
  SUM(bytes) AS total_bytes,
  ROUND(100.0 * SUM(bytes) / (SELECT SUM(bytes) FROM v_bgp_flows), 2) AS byte_share_pct
FROM v_bgp_flows
GROUP BY as_dst
ORDER BY total_bytes DESC;
"

echo ""
echo "--- Per-Destination-Prefix Enriched Flows (v_bgp_flows) ---"
sqlite3 -header -column "$DB_PATH" "
SELECT
  as_src, as_dst, as_path, comms, local_pref, med, peer_ip_src,
  net_src, net_dst, packets, bytes, stamp_inserted
FROM v_bgp_flows
ORDER BY stamp_inserted DESC, bytes DESC;
"

# Verify baseline rows for both external prefixes exist and AS 65002 dominates bytes
B65002=$(sqlite3 "$DB_PATH" "SELECT COALESCE(SUM(bytes),0) FROM v_bgp_flows WHERE as_dst=65002 AND net_dst='198.51.100.0/24' AND comms='65002:100';")
B65003=$(sqlite3 "$DB_PATH" "SELECT COALESCE(SUM(bytes),0) FROM v_bgp_flows WHERE as_dst=65003 AND net_dst='203.0.113.0/24' AND comms='65003:200';")

if [[ "$B65002" -le 0 || "$B65003" -le 0 ]]; then
  echo "FAIL: Missing enriched baseline traffic rows (B65002=${B65002}, B65003=${B65003})" >&2
  exit 1
fi
if [[ "$B65002" -le "$B65003" ]]; then
  echo "FAIL: Expected AS 65002 bytes (${B65002}) > AS 65003 bytes (${B65003})" >&2
  exit 1
fi

echo ""
echo "[PASS] DEMO 03 complete: Baseline live traffic enriched in SQLite3 (AS65002=${B65002} B > AS65003=${B65003} B)."
