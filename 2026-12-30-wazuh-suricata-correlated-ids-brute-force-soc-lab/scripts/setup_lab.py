#!/usr/bin/env python3
"""scripts/setup_lab.py — Replicate the Wazuh + Suricata Correlated IDS & Brute-Force SOC GNS3 lab."""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
LAB_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = LAB_DIR / "configs"


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def main():
    print("[1/4] Building local lab container images (DMZ App + Host-Based Suricata & Attacker)...")
    subprocess.run(["docker", "build", "-f", str(CFG_DIR / "Dockerfile.dmz-app"), "-t", "ag-wazuh-dmz-app:latest", str(CFG_DIR)], check=True)
    subprocess.run(["docker", "build", "-f", str(CFG_DIR / "Dockerfile.attacker"), "-t", "ag-wazuh-attacker:latest", str(CFG_DIR)], check=True)

    print("[2/4] Starting Wazuh single-node SOC stack (configs/wazuh-stack)...")
    stack_dir = CFG_DIR / "wazuh-stack"
    if (stack_dir / "docker-compose.yml").exists():
        subprocess.run(["docker", "compose", "-f", str(stack_dir / "docker-compose.yml"), "up", "-d"], check=True)

    print("[3/4] Creating & starting GNS3 topology via build_gns3_lab.py...")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_gns3_lab
    pid, node_map = build_gns3_lab.build_lab()
    for name, nid in node_map.items():
        api("POST", f"/projects/{pid}/nodes/{nid}/start")
        print(f"  started {name}")

    print("[4/4] Deploy configs/local.rules + configs/suricata.yaml onto DMZ-App and configs/local_rules.xml onto Wazuh Manager.")
    print("READY: Run 'scripts/run_demo_steps.sh' to execute attack replay, eve.json -> Wazuh correlation, and verification.")


if __name__ == "__main__":
    main()
