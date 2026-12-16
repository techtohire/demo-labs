#!/usr/bin/env bash
# Run the live AI Change Copilot E2E test suite on the `ctrl` node.
# Usage: bash tests/run_lab_tests.sh [--only versions,baseline,ticket1,ticket2,ticket3,reset]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_PY="${HOME}/copilot-lab/.venv/bin/python3"

if [[ ! -x "${VENV_PY}" ]]; then
    echo "ERROR: Python venv not found at ${VENV_PY}" >&2
    exit 1
fi

cd "${LAB_ROOT}"
"${VENV_PY}" -u "${SCRIPT_DIR}/run_lab_tests.py" "$@"
"${VENV_PY}" -u "${SCRIPT_DIR}/redact.py" --audit "${SCRIPT_DIR}/raw_outputs"
