#!/usr/bin/env bash
set -euo pipefail

# Snapshot live Zeek logs cleanly and import them into RITA v5 ClickHouse.
# Usage:
#   ./rita_import.sh [--dataset branch_lab] [--logs /path/to/zeek/logs] [--no-rebuild]

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DATASET="branch_lab"
LOGS_DIR=""
REBUILD_FLAG="--rebuild"

while [[ $# -gt 0 ]]; do
    case "$1" in
        -d|--dataset)
            DATASET="$2"
            shift 2
            ;;
        --dataset=*)
            DATASET="${1#*=}"
            shift
            ;;
        -l|--logs)
            LOGS_DIR="$2"
            shift 2
            ;;
        --logs=*)
            LOGS_DIR="${1#*=}"
            shift
            ;;
        --no-rebuild)
            REBUILD_FLAG=""
            shift
            ;;
        -h|--help)
            echo "Usage: $0 [dataset] [--dataset branch_lab] [--logs /path/to/logs] [--no-rebuild]"
            exit 0
            ;;
        -*)
            echo "Unknown option: $1" >&2
            exit 2
            ;;
        *)
            DATASET="$1"
            shift
            ;;
    esac
done

if [[ -z "${LOGS_DIR}" ]]; then
    echo "[rita_import] Taking clean snapshot of live Zeek logs..."
    LOGS_DIR="$("${SCRIPT_DIR}/run_zeek.sh" snapshot)"
fi

echo "[rita_import] Snapshot directory: ${LOGS_DIR}"
ls -lh "${LOGS_DIR}"

echo "[rita_import] Importing into RITA v5 dataset '${DATASET}'..."
RITA_CMD=(sudo /usr/local/bin/rita import "--database=${DATASET}" "--logs=${LOGS_DIR}")
if [[ -n "${REBUILD_FLAG}" ]]; then
    RITA_CMD+=("${REBUILD_FLAG}")
fi
"${RITA_CMD[@]}"

echo "[rita_import] RITA v5 summary for dataset '${DATASET}':"
sudo /usr/local/bin/rita view --stdout=true --limit=20 "${DATASET}"
echo "[rita_import] Done."
