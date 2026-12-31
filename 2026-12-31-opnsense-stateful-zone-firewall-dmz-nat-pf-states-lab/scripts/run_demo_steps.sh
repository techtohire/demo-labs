#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Apply OPNsense 3-Zone Stateful Policy, DMZ Port-Forward NAT & Verify.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

echo "=== STEP 1: Provision GNS3 3-zone OPNsense lab ==="
python3 scripts/setup_lab.py

echo "=== STEP 2: Apply 3-zone stateful firewall & DMZ NAT policy via OPNsense API ==="
python3 scripts/apply_opnsense_policy.py

echo "=== STEP 3: Run automated pf state & zone-isolation verification ==="
python3 scripts/verify.py
