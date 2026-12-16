#!/usr/bin/env bash
# Quick routing and firewall verification helper (run on `sensor`).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "${SCRIPT_DIR}/push_configs.py" --verify-only
