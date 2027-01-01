#!/usr/bin/env bash
# Recreate the 6-node Read-Only MCP Network Diagnostics Agent GNS3 topology.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$SCRIPT_DIR/build_gns3_lab.py"
echo "GNS3 project created! Export OLLAMA_HOST=http://127.0.0.1:11436 (your private Ollama GPU tunnel), start nodes, apply configs/core-iosv.cfg & configs/edge-ceos.cfg, then run scripts/run_demo_steps.sh."
