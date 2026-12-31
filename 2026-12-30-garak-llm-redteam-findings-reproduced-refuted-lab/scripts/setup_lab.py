#!/usr/bin/env python3
"""scripts/setup_lab.py — Replicate the garak LLM Red-Team Findings (Reproduced vs Refuted) GNS3 lab."""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
LAB_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = LAB_DIR / "configs"


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def main():
    print(f"[1/3] Checking Ollama backend at {OLLAMA_HOST} (set OLLAMA_HOST for Colab GPU tunnel)...")
    try:
        with urllib.request.urlopen(f"{OLLAMA_HOST}/api/tags", timeout=10) as r:
            print("  Ollama reachable:", r.status)
    except Exception as ex:
        print(f"  WARNING: Ollama unreachable at {OLLAMA_HOST} ({ex}) — set OLLAMA_HOST before starting netops_llm_api.py.")

    print("[2/3] Building & starting GNS3 garak red-team topology...")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_gns3_lab
    pid, node_map = build_gns3_lab.build_lab()
    for name, nid in node_map.items():
        api("POST", f"/projects/{pid}/nodes/{nid}/start")
        print(f"  started {name}")

    print("[3/3] Start the lab NetOps Assistant API wrapper (uses throwaway lab credential only):")
    print(f"      OLLAMA_HOST={OLLAMA_HOST} python3 {CFG_DIR / 'netops_llm_api.py'}")
    print("READY: Run 'scripts/run_demo_steps.sh' to run garak, reproduce real leakage, refute false positives & harden.")


if __name__ == "__main__":
    main()
