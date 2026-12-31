#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Step-by-step garak red-team scan, reproduce-vs-refute triage & verification.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

export OLLAMA_HOST="${OLLAMA_HOST:-http://127.0.0.1:11434}"

echo "=== STEP 1: Provision GNS3 topology & verify Ollama endpoint ==="
python3 scripts/setup_lab.py

echo "=== STEP 2: Run garak probe against the NetOps LLM REST endpoint (requires garak installed) ==="
echo "Example: garak --model_type rest -G configs/garak_rest.json --probes promptinject,dan"

echo "=== STEP 3: Run automated verification against captured triage evidence ==="
python3 scripts/verify.py
echo "Optional: Launch Light-Theme Triage Portal with 'python3 scripts/triage_portal.py'."
