#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ ! -f ".venv/bin/activate" ]]; then
  echo "ERROR: .venv not found. Create the Python 3.12 venv and install lab/requirements.txt first." >&2
  exit 1
fi

# shellcheck disable=SC1091
source .venv/bin/activate

mkdir -p out

{
  echo "python: $(python --version)"
  echo "camel-ai: $(python -c 'import camel; print(camel.__version__)')"
  echo "ollama: $(ollama --version)"
  echo "ollama_model: $(ollama list | awk 'NR==1 || $1 ~ /^qwen3:8b/ {print $1, $2, $3, $4}' | tr '\n' '; ' | sed 's/; $//')"
  echo "pinned_packages:"
  pip freeze | grep -iE '^(camel-ai|mcp|openai|pydantic|httpx)=' | sed 's/^/  /'
} > out/versions.txt

echo "Recorded out/versions.txt:"
cat out/versions.txt
echo ""

python -u lab/tabletop.py 2>&1 | tee out/tabletop_run.log
