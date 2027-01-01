#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Step-by-step BIND9 DNSSEC (AD vs SERVFAIL vs +cd), delv +rtrace & RPZ verification.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

echo "=== STEP 1: Provision 5-node BIND9 DNSSEC + MikroTik CHR GNS3 lab ==="
python3 scripts/setup_lab.py

echo "=== STEP 2: Key verification commands to execute on Workstation-Client ==="
echo "  1) Valid signed domain (AD flag):  dig +dnssec bank.corp.test @10.199.20.10"
echo "  2) Tampered RRSIG (SERVFAIL):      dig +dnssec tampered.corp.test @10.199.20.10"
echo "  3) Checking-disabled contrast:     dig +cd tampered.corp.test @10.199.20.10"
echo "  4) Chain-of-trust trace:           delv +rtrace @10.199.20.10 bank.corp.test"
echo "  5) Concise RPZ block (NXDOMAIN):   dig c2-beacon.evil.test @10.199.20.10"
echo "  6) MikroTik :53 bypass block:      dig +time=2 +tries=1 bank.corp.test @198.51.100.10"

echo "=== STEP 3: Run automated 5-check verification against captures/dnssec-rpz-evidence.json ==="
python3 scripts/verify.py
echo "Optional: Launch Light-Theme Audit Portal with 'python3 scripts/dnssec_audit_portal.py'."
