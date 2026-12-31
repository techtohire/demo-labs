#!/usr/bin/env python3
"""scripts/setup_lab.py — Replicate the Ollama LLM Syslog Triage (Cisco + Arista) GNS3 lab."""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
LAB_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def main():
    print(f"[1/3] Checking Ollama endpoint at {OLLAMA_HOST} (set OLLAMA_HOST env var for Colab/remote GPU tunnel)...")
    try:
        with urllib.request.urlopen(f"{OLLAMA_HOST}/api/tags", timeout=10) as r:
            print("  Ollama reachable:", r.status)
    except Exception as ex:
        print(f"  WARNING: Ollama not reachable at {OLLAMA_HOST} ({ex}) — start Ollama or set OLLAMA_HOST before triage.")

    print("[2/3] Building & starting GNS3 multi-vendor Cisco + Arista topology...")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_gns3_lab
    pid, node_map = build_gns3_lab.build_lab()
    for name, nid in node_map.items():
        api("POST", f"/projects/{pid}/nodes/{nid}/start")
        print(f"  started {name}")

    print("[3/3] Apply configs/cisco-core-1.cfg, configs/arista-dist-2.cfg, and configs/cisco-branch-3.cfg to their nodes.")
    print("READY: Run 'scripts/run_demo_steps.sh' to execute real syslog capture, LLM triage, claim verification & refutation.")


if __name__ == "__main__":
    main()
