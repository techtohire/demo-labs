#!/usr/bin/env bash
set -euo pipefail
EVE="${1:-/lab/logs/eve.json}"

echo "=== 1. EVE JSON Event Type Breakdown ==="
jq -r '.event_type' "$EVE" | sort | uniq -c | sort -rn

echo ""
echo "=== 2. Top Triggered IDS Signatures (SID, Severity, Count) ==="
jq -r 'select(.event_type=="alert") | "\(.alert.signature_id) | sev=\(.alert.severity) | \(.alert.signature)"' "$EVE" \
  | sort | uniq -c | sort -rn

echo ""
echo "=== 3. Alert Triage Table (Timestamp, Src -> Dst, Proto, SID, Signature) ==="
jq -r 'select(.event_type=="alert") | [(.timestamp[0:19]), "\(.src_ip):\(.src_port)", "->", "\(.dest_ip):\(.dest_port)", .proto, ("SID:" + (.alert.signature_id|tostring)), .alert.signature] | @tsv' "$EVE"

echo ""
echo "=== 4. Top Attacking Source IPs & Targeted Destinations ==="
jq -r 'select(.event_type=="alert") | "\(.src_ip) -> \(.dest_ip):\(.dest_port) [\(.alert.category)]"' "$EVE" \
  | sort | uniq -c | sort -rn

echo ""
echo "=== 5. Sample Full Enriched Alert JSON (SQLi + TLS SNI) ==="
jq -c 'select(.event_type=="alert" and (.alert.signature_id==9001001 or .alert.signature_id==9001005)) | {timestamp, community_id, src_ip, dest_ip, dest_port, app_proto, sid: .alert.signature_id, signature: .alert.signature, http_uri: .http.url, tls_sni: .tls.sni}' "$EVE" | head -n 4
