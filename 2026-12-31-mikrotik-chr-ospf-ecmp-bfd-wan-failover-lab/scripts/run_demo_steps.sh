#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Provision MikroTik CHR Dual-WAN lab, show fault/ECMP steps & verify.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

echo "=== STEP 1: Provision 6-node MikroTik CHR 7.25.1 GNS3 lab ==="
python3 scripts/setup_lab.py

echo "=== STEP 2: Reproducible Silent L2 Blackhole & ECMP commands (from configs/ecmp-and-silent-fault.sh) ==="
cat configs/ecmp-and-silent-fault.sh

echo "=== STEP 3: Run automated 4-check verification ==="
python3 scripts/verify.py
echo "Optional: Launch Light-Theme Benchmark Portal with 'python3 scripts/mikrotik_bfd_portal.py'."
