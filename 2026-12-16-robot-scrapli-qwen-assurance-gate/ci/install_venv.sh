#!/usr/bin/env bash
# Create and verify the pinned Robot Framework + Scrapli Python virtual environment
# at /home/netops/rf-lab/.venv on the `ci` node (Ubuntu 24.04, Python 3.12).
set -euo pipefail

export PATH="/usr/local/bin:/usr/bin:/bin:${PATH:-}"
export NO_COLOR=1

LAB_DIR="${RF_LAB_DIR:-/home/netops/rf-lab}"
VENV_DIR="${RF_VENV_DIR:-${LAB_DIR}/.venv}"
REQ_FILE="${LAB_DIR}/ci/requirements.txt"
FREEZE_OUT=""
RECREATE=0

usage() {
    echo "Usage: $0 [--recreate] [--write-freeze <path>]"
    echo "  --recreate            Remove and recreate ${VENV_DIR} from scratch."
    echo "  --write-freeze PATH   Write exact 'pip freeze' output to PATH."
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --recreate)
            RECREATE=1
            shift
            ;;
        --write-freeze)
            FREEZE_OUT="${2:-}"
            if [[ -z "${FREEZE_OUT}" ]]; then
                echo "ERROR: --write-freeze requires a path argument." >&2
                exit 2
            fi
            shift 2
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown argument: $1" >&2
            usage
            exit 2
            ;;
    esac
done

echo "=== [1/4] Checking Python 3 and requirements file ==="
if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 not found in PATH." >&2
    exit 1
fi
python3 --version

if [[ ! -f "${REQ_FILE}" ]]; then
    echo "ERROR: Requirements file not found: ${REQ_FILE}" >&2
    exit 1
fi

echo "=== [2/4] Preparing virtual environment at ${VENV_DIR} ==="
if [[ "${RECREATE}" -eq 1 && -d "${VENV_DIR}" ]]; then
    echo "Removing existing venv ${VENV_DIR}..."
    rm -rf "${VENV_DIR}"
fi

if [[ ! -d "${VENV_DIR}" ]]; then
    python3 -m venv "${VENV_DIR}"
fi

VENV_PY="${VENV_DIR}/bin/python"
VENV_PIP="${VENV_DIR}/bin/pip"

echo "=== [3/4] Upgrading pip and installing pinned requirements ==="
"${VENV_PY}" -m pip install --no-color --upgrade pip setuptools wheel
"${VENV_PIP}" install --no-color -r "${REQ_FILE}"

echo "=== [4/4] Verifying Robot Framework, libdoc, and Scrapli stack ==="
# Note: Robot Framework CLI `--version` and `--help` exit with code 251 (INFO_PRINTED).
robot_ver="$("${VENV_DIR}/bin/robot" --version 2>&1 || true)"
echo "${robot_ver}"
if [[ "${robot_ver}" != Robot\ Framework* ]]; then
    echo "ERROR: Unexpected robot --version output: ${robot_ver}" >&2
    exit 1
fi

libdoc_hdr="$("${VENV_DIR}/bin/libdoc" --help 2>&1 | head -n 1 || true)"
echo "${libdoc_hdr}"
if [[ "${libdoc_hdr}" != Libdoc* ]]; then
    echo "ERROR: Unexpected libdoc --help output: ${libdoc_hdr}" >&2
    exit 1
fi

"${VENV_PY}" - <<'PY'
import importlib.metadata as md
import paramiko
import requests
import robot
import robot.libdoc
import scrapli
import scrapli_community
import yaml
from scrapli import Scrapli
from scrapli.driver import GenericDriver

# Verify Scrapli + scrapli-community vyos_vyos + paramiko driver instantiation.
probe = Scrapli(
    host="127.0.0.1",
    platform="vyos_vyos",
    auth_username="vyos",
    transport="paramiko",
    auth_strict_key=False,
)
assert probe is not None
assert GenericDriver is not None

pkgs = [
    "robotframework",
    "scrapli",
    "scrapli-community",
    "paramiko",
    "PyYAML",
    "requests",
]
print("Verified imports and installed versions:")
for name in pkgs:
    print(f"  {name}=={md.version(name)}")
PY

if [[ -n "${FREEZE_OUT}" ]]; then
    "${VENV_PIP}" freeze > "${FREEZE_OUT}"
    echo "Wrote pip freeze to ${FREEZE_OUT}"
fi

echo ""
echo "=== Virtual environment ready: ${VENV_DIR} ==="
