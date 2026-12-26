#!/usr/bin/env python3
"""Automated SecOps Rogue-Host Quarantine script driven by WatchYourLAN's REST API.

Queries WatchYourLAN (/api/all) for any unauthorized asset (Known == 0),
and applies a Linux PBR blackhole quarantine rule on Core-Router to block
the rogue host from reaching Server-LAN (10.40.20.0/24).

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/soc_quarantine_rogue.py
"""
import json
import os
import subprocess
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-watchyourlan-rogue-device-secops")


def get_containers():
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects", timeout=30) as resp:
        projects = json.loads(resp.read().decode("utf-8"))
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"Project {PROJECT_NAME!r} not found.")
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{proj['project_id']}/nodes", timeout=30) as resp:
        nodes = json.loads(resp.read().decode("utf-8"))
    return {
        n["name"]: n["properties"]["container_id"]
        for n in nodes
        if n.get("node_type") == "docker" and n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def main():
    c = get_containers()
    raw = dexec(c["WYL-Sensor"], "curl -sS http://127.0.0.1:8840/api/all").stdout
    hosts = json.loads(raw)
    rogues = [h for h in hosts if h.get("Known", 0) == 0 and h.get("Now", 0) == 1]
    if not rogues:
        print("[=] No active unauthorized (Known=0) hosts found in WatchYourLAN.")
        return

    print(f"[!] WatchYourLAN reported {len(rogues)} unauthorized active host(s):")
    for r in rogues:
        ip = r["IP"]
        mac = r["Mac"]
        iface = r["Iface"]
        print(f"    - ROGUE DETECTED: IP={ip} MAC={mac} iface={iface} -> Applying PBR Blackhole Quarantine on Core-Router")
        dexec(c["Core-Router"], f"ip rule del from {ip}/32 blackhole 2>/dev/null || true")
        res = dexec(c["Core-Router"], f"ip rule add from {ip}/32 priority 100 blackhole")
        if res.returncode != 0:
            raise RuntimeError(f"Failed to quarantine {ip}: {res.stderr}")
    print("\n=== CORE-ROUTER ACTIVE QUARANTINE RULES ===")
    print(dexec(c["Core-Router"], "ip rule show").stdout)


if __name__ == "__main__":
    main()
