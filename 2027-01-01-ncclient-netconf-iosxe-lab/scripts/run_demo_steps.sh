#!/usr/bin/env bash
# Run every NETCONF automation step live against IOSXE-RTR01 (10.190.0.11:830).
set -euo pipefail

export IOSXE_HOST="${IOSXE_HOST:-10.190.0.11}"
export IOSXE_USER="${IOSXE_USER:-netops}"
export IOSXE_PASS="${IOSXE_PASS:-NetconfLab2027!}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== 1) Hello & Server Capabilities ==="
python3 "$SCRIPT_DIR/01_hello_capabilities.py"

echo "=== 2) Full <get-config source='running'> ==="
python3 "$SCRIPT_DIR/02_get_config_full.py"

echo "=== 3) Subtree-Filtered <get-config> (Interfaces Only) ==="
python3 "$SCRIPT_DIR/03_get_config_filter.py"

echo "=== 4) Transactional <edit-config> + <validate> + <commit> + <save-config> ==="
python3 "$SCRIPT_DIR/04_edit_config_commit.py"

echo "=== 5) Verification #1: Filtered NETCONF Readback ==="
python3 "$SCRIPT_DIR/05_verify_readback.py"

echo "=== 6) YANG Schema Validation Rejection Test ==="
python3 "$SCRIPT_DIR/06_validate_error_and_rollback.py" validate-fail

echo "=== 7) Deliberate Rollback & Restore ==="
python3 "$SCRIPT_DIR/06_validate_error_and_rollback.py" rollback
python3 "$SCRIPT_DIR/04_edit_config_commit.py"
