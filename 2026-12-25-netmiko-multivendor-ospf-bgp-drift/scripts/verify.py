#!/usr/bin/env python3
"""Host-side wrapper to execute automated Netmiko verification inside Auto-Ctrl.

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import subprocess
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-netmiko-multivendor-ospf-bgp-drift")


def main():
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects", timeout=30) as resp:
        projects = json.loads(resp.read().decode("utf-8"))
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"GNS3 project {PROJECT_NAME!r} not found.")
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{proj['project_id']}/nodes", timeout=30) as resp:
        nodes = json.loads(resp.read().decode("utf-8"))
    ctrl = next((n for n in nodes if n["name"] == "Auto-Ctrl"), None)
    if not ctrl:
        raise RuntimeError("Auto-Ctrl node not found.")
    cid = ctrl["properties"]["container_id"]
    res = subprocess.run(
        ["docker", "exec", cid, "python3", "/opt/netmiko-lab/scripts/netmiko_automation.py", "verify"],
    )
    sys.exit(res.returncode)


if __name__ == "__main__":
    main()
