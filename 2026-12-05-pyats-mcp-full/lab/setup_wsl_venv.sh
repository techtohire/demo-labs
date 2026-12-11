#!/usr/bin/env bash
set -euo pipefail
VENV="$HOME/remake-pyats-venv"
if [ ! -d "$VENV" ]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install -q --upgrade pip wheel
"$VENV/bin/pip" install -q "setuptools<81" "pyats[full]==25.2.0" "mcp>=2.3.0,<3.0.0" "pydantic>=2.0.0,<3.0.0" "python-dotenv>=1.0.0,<2.0.0" "requests>=2.31.0,<3.0.0" paramiko httpx
"$VENV/bin/pip" install -q --force-reinstall "setuptools<81"
"$VENV/bin/python" -c "import pyats, genie, unicon, mcp; print('PYATS_OK', pyats.__version__)"
