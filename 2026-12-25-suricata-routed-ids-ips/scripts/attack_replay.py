#!/usr/bin/env python3
"""Replay benign, attack, lateral-movement, and segmentation-bypass traffic across the GNS3 lab.

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/attack_replay.py
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-suricata-routed-ids-ips")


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


def run_http(cid: str, host: str, port: int, path: str, headers=None, timeout: float = 4.0):
    headers = headers or {}
    hdr_json = json.dumps(headers)
    py = (
        "import http.client, json, sys; "
        f"c = http.client.HTTPConnection({host!r}, {port}, timeout={timeout}); "
        f"c.request('GET', {path!r}, headers=json.loads({hdr_json!r})); "
        "r = c.getresponse(); body = r.read().decode('utf-8', 'replace'); "
        "print(r.status, body[:160])"
    )
    res = subprocess.run(["docker", "exec", cid, "python3", "-c", py], capture_output=True, text=True)
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def main():
    c = get_containers()

    print("[1/6] Benign WAN -> DMZ health check (should return 200, NO alert)...")
    rc, out, err = run_http(c["WAN-Client"], "172.16.10.10", 8080, "/api/health", {"User-Agent": "Mozilla/5.0"})
    print(f"      rc={rc} {out or err}")

    print("[2/6] Attack 1 (SID 1000001): SQL Injection from WAN -> DMZ...")
    rc, out, err = run_http(
        c["WAN-Client"],
        "172.16.10.10",
        8080,
        "/api/users?id=1%20UNION%20SELECT%20username,password%20FROM%20users",
        {"User-Agent": "Mozilla/5.0"},
    )
    print(f"      rc={rc} {out or err}")

    print("[3/6] Attack 2 (SID 1000002): Path Traversal probe from WAN -> DMZ...")
    rc, out, err = run_http(
        c["WAN-Client"],
        "172.16.10.10",
        8080,
        "/static/../../../../etc/passwd",
        {"User-Agent": "Mozilla/5.0"},
    )
    print(f"      rc={rc} {out or err}")

    print("[4/6] Attack 3 (SID 1000003): Automated scanner User-Agent (sqlmap)...")
    rc, out, err = run_http(
        c["WAN-Client"],
        "172.16.10.10",
        8080,
        "/login",
        {"User-Agent": "sqlmap/1.8.12#stable (https://sqlmap.org)"},
    )
    print(f"      rc={rc} {out or err}")

    print("[5/6] Attack 4 (SID 1000004): East-West DMZ -> Corp lateral payroll exfil...")
    rc, out, err = run_http(
        c["DMZ-Web"],
        "10.10.20.10",
        8000,
        "/internal/payroll/export?year=2026",
        {"User-Agent": "curl/8.5", "X-Exfil-Token": "exfil-991a"},
    )
    print(f"      rc={rc} {out or err}")

    print("[6/6] Attack 5 (SID 1000005): Unauthorized direct WAN -> Corp TCP SYN probe (firewall should DROP)...")
    rc, out, err = run_http(
        c["WAN-Client"],
        "10.10.20.10",
        8000,
        "/internal/payroll",
        {"User-Agent": "Probe/1.0"},
        timeout=2.5,
    )
    print(f"      rc={rc} (expected non-zero timeout/drop) {out or err.splitlines()[-1] if err else ''}")

    time.sleep(2)
    print("\n=== SURICATA FAST.LOG ON IDS-FW ===")
    fast = subprocess.run(
        ["docker", "exec", c["IDS-FW"], "cat", "/var/log/suricata/fast.log"],
        capture_output=True,
        text=True,
    )
    print(fast.stdout or "(no alerts yet)")


if __name__ == "__main__":
    main()
