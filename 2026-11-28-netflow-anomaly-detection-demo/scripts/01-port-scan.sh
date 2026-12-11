#!/usr/bin/env bash
# Pattern 1: Controlled TCP SYN port scan from lab-scanner (192.0.2.20) to lab-web (10.198.51.10)
set -euo pipefail
echo "[pattern-1] Running nmap TCP SYN scan of ports 1-120 against 10.198.51.10 (lab-web)..."
nmap -sS -Pn -T4 -p 1-120 --max-retries 1 10.198.51.10
echo "[pattern-1] Port scan complete."
