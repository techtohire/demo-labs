#!/usr/bin/env bash
set -euo pipefail

# End-to-end local-only GPT Researcher demo runner.
# Runs from the current lab directory (e.g. ~/swarm-gptr or ~/gptr-lab).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_DIR="${VENV_DIR:-$SCRIPT_DIR/.venv}"
CORPUS_DIR="${CORPUS_DIR:-$SCRIPT_DIR/corpus}"
OUT_DIR="${OUT_DIR:-$SCRIPT_DIR/outputs}"
OLLAMA_URL="${OLLAMA_BASE_URL:-http://127.0.0.1:11434}"
LLM_MODEL="${LLM_MODEL:-qwen3:8b}"
EMBED_MODEL="${EMBED_MODEL:-nomic-embed-text}"

mkdir -p "$OUT_DIR"

echo "=== 1. Checking local Ollama service ==="
curl -fsS "$OLLAMA_URL/api/tags" >/dev/null
echo "Ollama reachable at $OLLAMA_URL"

if ! ollama list | awk '{print $1}' | grep -q "^${LLM_MODEL}"; then
  echo "ERROR: Required LLM model '$LLM_MODEL' is not pulled in Ollama." >&2
  exit 1
fi

if ! ollama list | awk '{print $1}' | grep -q "^${EMBED_MODEL}"; then
  echo "Pulling local embedding model: $EMBED_MODEL"
  ollama pull "$EMBED_MODEL"
fi

echo "=== 2. Setting up Python virtual environment ==="
if [ ! -d "$VENV_DIR" ]; then
  python3 -m venv "$VENV_DIR"
fi
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"

python -m pip install --upgrade pip -q
python -m pip install -r requirements.txt

echo "=== 3. Recording installed package versions ==="
python -c "
import importlib.metadata as m
pkgs = ['gpt-researcher', 'langchain-ollama', 'ollama', 'langchain-community', 'langchain-core', 'python-dotenv']
for p in pkgs:
    try:
        print(f'{p}=={m.version(p)}')
    except m.PackageNotFoundError:
        print(f'{p}==NOT_INSTALLED')
" | tee "$OUT_DIR/versions.txt"

echo "=== 4. Listing local corpus files ==="
ls -1 "$CORPUS_DIR"

echo "=== 5. Running GPT Researcher (local-only, no web search) ==="
python run_research.py \
  --corpus "$CORPUS_DIR" \
  --out-brief "$OUT_DIR/brief.md" \
  --out-timings "$OUT_DIR/timings.json" \
  --llm-model "$LLM_MODEL" \
  --embed-model "$EMBED_MODEL"

echo "=== 6. Verifying citations against local corpus ==="
python verify_citations.py \
  --brief "$OUT_DIR/brief.md" \
  --corpus "$CORPUS_DIR" \
  --json "$OUT_DIR/citation_report.json"

echo "=== Demo complete ==="
