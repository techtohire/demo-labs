#!/usr/bin/env bash
# FastNetMon Community notify hook for RTBH incident logging.
# BGP RTBH announce/withdraw is handled natively by FastNetMon 1.2.6 GoBGP v3 gRPC.
# Args passed by FastNetMon:
#   $1 = victim IP
#   $2 = data_direction (incoming|outgoing|other)
#   $3 = pps_as_string
#   $4 = action (ban|unban|attack_details)
# Stdin: attack details text (provided on ban and attack_details).

set -u

LOG_DIR="/var/log/fastnetmon_rtbh"
mkdir -p "$LOG_DIR"
chmod 755 "$LOG_DIR"

IP="${1:-unknown}"
DIRECTION="${2:-unknown}"
PPS="${3:-0}"
ACTION="${4:-unknown}"
TS_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
TS_FILE="$(date -u +%Y%m%dT%H%M%SZ)"

DETAILS_FILE=""
TMP_IN="$(mktemp)"
trap "rm -f \"$TMP_IN\"" EXIT

if [ ! -t 0 ]; then
  timeout 2 cat > "$TMP_IN" 2>/dev/null || true
fi

if [ -s "$TMP_IN" ] && [ "$ACTION" != "unban" ]; then
  DETAILS_FILE="${LOG_DIR}/attack_${TS_FILE}_${IP}_${ACTION}.txt"
  cp "$TMP_IN" "$DETAILS_FILE"
  cp "$TMP_IN" "${LOG_DIR}/latest_attack.txt"
  chmod 644 "$DETAILS_FILE" "${LOG_DIR}/latest_attack.txt"
fi

python3 - "$LOG_DIR/events.jsonl" "$TS_UTC" "$IP" "$DIRECTION" "$PPS" "$ACTION" "$DETAILS_FILE" << "PYEOF"
import json, sys, os
out_path, ts, ip, direction, pps, action, details_file = sys.argv[1:8]
rec = {
    "timestamp_utc": ts,
    "ip": ip,
    "direction": direction,
    "pps": int(pps) if pps.isdigit() else pps,
    "action": action,
    "details_file": details_file or None,
}
with open(out_path, "a", encoding="utf-8") as f:
    f.write(json.dumps(rec) + "\n")
os.chmod(out_path, 0o644)
PYEOF

exit 0
