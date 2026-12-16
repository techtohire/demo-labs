#!/usr/bin/env bash
# Demo Step 03: Snapshot Zeek Logs, Import into RITA v5 + ClickHouse, and Export Enriched Candidates.
# Run on demo-lab or directly on sensor: bash ~/rita-lab/demo/03_run_rita_import_and_export.sh

set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_demo.sh
source "${SCRIPT_DIR}/lib_demo.sh"

DATASET="${1:-branch_lab}"
EXPORT_OUT="/tmp/demo_rita_export.json"

banner "Step 03: RITA v5.1.2 + ClickHouse Import & Enriched Beacon Export"

step "1. Confirm RITA v5 ClickHouse container is healthy on sensor"
run_on_sensor 'sudo docker ps --format "table {{.Names}}\t{{.Image}}\t{{.Status}}"'

step "2. Snapshot live Zeek logs and import into RITA v5 dataset '${DATASET}'"
run_on_sensor "bash ~/rita-lab/sensor/rita_import.sh --dataset ${DATASET}"

warn "Notice how RITA v5 scores BOTH the benign APT control (10.20.0.20 -> 198.51.100.30) and the simulated beacon (10.20.0.10 -> 198.51.100.10) at or near 1.000!"

step "3. Export RITA v5 top candidates enriched with Zeek conn/http/dns context"
run_on_sensor "~/rita-lab/.venv/bin/python ~/rita-lab/sensor/rita_export.py --dataset ${DATASET} --zeek-dir /var/log/zeek-lab/snapshots/latest --top 10 --out ${EXPORT_OUT}"

step "4. Preview exported candidate metrics (src -> dst, RITA score, intervals, HTTP hosts/UAs)"
run_on_sensor "~/rita-lab/.venv/bin/python -c 'import json; d=json.load(open(\"${EXPORT_OUT}\")); print(\"Dataset: %s  Window: %.1fs  Candidates: %d\" % (d[\"dataset\"], d[\"capture_window\"][\"duration_seconds\"], len(d[\"candidates\"]))); [print(\"  %-12s -> %-14s  score=%.3f  conns=%3d  med=%ss  mad=%ss  UAs=%s\" % (c[\"src_ip\"], c[\"dst_ip\"], c[\"beacon_score\"], c[\"connection_count\"], c.get(\"zeek_conn\",{}).get(\"interval_seconds\",{}).get(\"median\"), c.get(\"zeek_conn\",{}).get(\"interval_seconds\",{}).get(\"mad\"), c.get(\"zeek_http\",{}).get(\"user_agents\"))) for c in d[\"candidates\"]]'"

note "Step 03 complete. Enriched candidate JSON saved at sensor:${EXPORT_OUT}."
