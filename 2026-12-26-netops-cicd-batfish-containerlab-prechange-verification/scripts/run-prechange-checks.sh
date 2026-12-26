#!/usr/bin/env bash
# Local NetOps CI/CD Pre-Change Verification Harness
# Runs offline BGP/prefix-list/ACL checks + validates Containerlab & GitHub Actions YAML.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== 1. Validate YAML syntax (Containerlab + GitHub Actions) ==="
python3 -c "
import yaml, pathlib
for p in [
    pathlib.Path('${SCRIPT_DIR}/clab/topology.clab.yml'),
    pathlib.Path('${SCRIPT_DIR}/.github/workflows/netops-prechange-gate.yml'),
]:
    yaml.safe_load(p.read_text(encoding='utf-8'))
    print(f'  YAML OK: {p.name}')
"

echo "=== 2. Run Self-Test (Proves Baseline PASS & Broken PR FAIL) ==="
python3 "${SCRIPT_DIR}/batfish/verify_network.py" --self-test

echo "=== 3. Verify Baseline Snapshot Directly ==="
python3 "${SCRIPT_DIR}/batfish/verify_network.py" \
  --snapshot-dir "${SCRIPT_DIR}/configs/baseline" \
  --clab "${SCRIPT_DIR}/clab/topology.clab.yml"

echo "=== ALL PRE-CHANGE CHECKS COMPLETED ==="
