#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Provision pyATS/Genie Ring, Capture Pre/Post Diffs, Catch Redundancy Regression & Verify.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

echo "=== STEP 1: Provision 7-node Multi-Vendor Cisco IOSv + Arista cEOS GNS3 lab ==="
python3 scripts/setup_lab.py

echo "=== STEP 2: Run pyATS/Genie pre-change -> post-change -> rollback diff workflow inside PyATS-Runner ==="
echo "  1) Pre-change snapshot:   genie learn ospf routing --testbed-file /lab/testbed.yaml --output /lab/pre"
echo "  2) Apply silent change:   Core-2 router ospf 1 -> passive-interface GigabitEthernet0/1 (Host-A -> Host-B ping still passes, ECMP silently lost!)"
echo "  3) Post-change snapshot:  genie learn ospf routing --testbed-file /lab/testbed.yaml --output /lab/post"
echo "  4) Automated gate check:  python3 /lab/change_gate.py --pre /lab/pre --post /lab/post --device Dist-1  (exits FAIL rc=1!)"
echo "  5) Rollback & re-check:   Core-2 router ospf 1 -> no passive-interface GigabitEthernet0/1, then genie learn -> change_gate.py (exits PASS rc=0!)"

echo "=== STEP 3: Run automated verification ==="
python3 scripts/verify.py
echo "Optional: Launch Light-Theme Diff Portal with 'python3 scripts/pyats_diff_portal.py'."
