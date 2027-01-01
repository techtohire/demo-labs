#!/usr/bin/env bash
# Run the full Zeek 8.0.12 + RITA v5.1.2 import, poller baselining, and verification flow.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEMO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
LOG_DIR="${ZEEK_LOG_DIR:-$DEMO_ROOT/captures/zeek_logs}"
echo "=== 1. Import Zeek conn.log + ssl.log into RITA v5.1.2 (raw) ==="
docker compose -f "$DEMO_ROOT/configs/docker-compose.rita.yml" run --rm \
  -v "$LOG_DIR:/tmp/zeek_logs:ro" rita \
  import --database=soc_hunt --logs=/tmp/zeek_logs --rebuild
echo "=== 2. View raw RITA v5.1.2 beacon scores (includes Legit-Poller!) ==="
docker compose -f "$DEMO_ROOT/configs/docker-compose.rita.yml" run --rm rita view --stdout soc_hunt
echo "=== 3. Re-import with Legit-Poller (198.51.100.90/32) baselined in never_included_subnets ==="
docker compose -f "$DEMO_ROOT/configs/docker-compose.rita.yml" run --rm \
  -v "$DEMO_ROOT/configs/rita-config-baselined.hjson:/config.hjson:ro" \
  -v "$LOG_DIR:/tmp/zeek_logs:ro" rita \
  import --database=soc_hunt_baselined --logs=/tmp/zeek_logs --rebuild
docker compose -f "$DEMO_ROOT/configs/docker-compose.rita.yml" run --rm rita view --stdout soc_hunt_baselined
echo "=== 4. Run automated 5-check verifier ==="
python3 "$SCRIPT_DIR/verify.py"
