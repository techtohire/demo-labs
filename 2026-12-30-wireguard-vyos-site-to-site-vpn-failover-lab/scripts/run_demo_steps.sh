#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Provision WireGuard VyOS lab, benchmark dual-WAN VPN failover & verify.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

echo "=== STEP 1: Provision WireGuard Dual-WAN VyOS GNS3 topology ==="
python3 scripts/setup_lab.py

echo "=== STEP 2: Measure encrypted WireGuard tunnel failover & hitless recovery ==="
python3 scripts/measure_vpn_failover.py

echo "=== STEP 3: Validate acceptance criteria ==="
python3 scripts/verify.py
echo "Optional: Launch Light-Theme Audit Portal with 'python3 scripts/audit_portal.py'."
