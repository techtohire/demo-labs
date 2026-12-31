#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Execute Ollama Syslog Triage, Live Claim Verification & Light-Theme Portal.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

export OLLAMA_HOST="${OLLAMA_HOST:-http://127.0.0.1:11434}"

echo "=== STEP 1: Provision GNS3 Cisco + Arista syslog lab ==="
python3 scripts/setup_lab.py

echo "=== STEP 2: Run LLM syslog triage & deterministic live-CLI claim verification ==="
python3 scripts/triage_and_verify.py

echo "=== STEP 3: Run automated verification checks ==="
python3 scripts/verify.py
echo "Optional: Launch Light-Theme Triage Portal with 'python3 scripts/portal_server.py'."
