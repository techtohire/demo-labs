#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Step-by-step Wazuh + Suricata SOC lab replication & verification.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

echo "=== STEP 1: Provision GNS3 topology + Wazuh stack ==="
python3 scripts/setup_lab.py

echo "=== STEP 2: Run automated SOC correlation verification ==="
python3 scripts/verify.py
echo "See README.md & demo-walkthrough.md for the exact curl/SSH brute-force & eve.json correlation commands."
