#!/usr/bin/env python3
"""scripts/setup_lab.py — Replicate the OPNsense 3-Zone Stateful Firewall, DMZ NAT & pf States GNS3 lab."""
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
LAB_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def main():
    print("[1/3] Building 3-zone OPNsense GNS3 topology (WAN Attacker / DMZ Web / Internal LAN)...")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_gns3_lab
    pid, node_map = build_gns3_lab.build_lab()

    print("[2/3] Starting all GNS3 nodes...")
    for name, nid in node_map.items():
        api("POST", f"/projects/{pid}/nodes/{nid}/start")
        print(f"  started {name}")

    print("[3/3] Once OPNsense finishes booting, apply 3-zone firewall & DMZ NAT rules:")
    print("      python3 scripts/apply_opnsense_policy.py")
    print("READY: Then run 'scripts/run_demo_steps.sh' or 'python3 scripts/verify.py'.")


if __name__ == "__main__":
    main()
