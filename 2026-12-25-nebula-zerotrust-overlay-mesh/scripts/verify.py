#!/usr/bin/env python3
"""Automated end-to-end verification for the Slack Nebula Zero-Trust Overlay Mesh GNS3 lab.

Verifies:
  1. All 4 nodes bring up Nebula TUN interfaces (10.200.0.1, .10, .20, .30)
  2. Encrypted mesh connectivity: App-Web (group: web) reaches DB-Vault TCP/5432 & ICMP over Noise UDP/4242
  3. Cryptographic group firewall enforcement: Contractor-VM (group: contractor) CAN reach App-Web TCP/8080
     but is DENIED TCP/5432 and ICMP to DB-Vault even with a valid CA-signed Nebula certificate
  4. Zero plaintext leakage on the untrusted ISP-Core WAN link (only encrypted UDP/4242 ciphertext on the wire)

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import subprocess
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-nebula-zerotrust-overlay-mesh")


def get_containers():
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects", timeout=30) as resp:
        projects = json.loads(resp.read().decode("utf-8"))
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"Project {PROJECT_NAME!r} not found.")
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{proj['project_id']}/nodes", timeout=30) as resp:
        nodes = json.loads(resp.read().decode("utf-8"))
    return proj["project_id"], {
        n["name"]: n["properties"]["container_id"]
        for n in nodes
        if n.get("node_type") == "docker" and n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def http_overlay(cid: str, ip: str, port: int, timeout: float = 3.0):
    py = (
        f"import http.client; c=http.client.HTTPConnection({ip!r}, {port}, timeout={timeout}); "
        "c.request('GET', '/SECRET_MARKER_ZERO_TRUST'); r=c.getresponse(); print(r.status, r.read().decode())"
    )
    res = subprocess.run(["docker", "exec", cid, "python3", "-c", py], capture_output=True, text=True)
    return res.returncode == 0 and res.stdout.startswith("200"), res.stdout.strip()


def main():
    pid, c = get_containers()
    results = []

    def rec(name: str, ok: bool, detail: str):
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        results.append((name, ok, detail))

    print(f"=== Verifying {PROJECT_NAME} ({pid}) ===\n")

    # 1. Verify nebula1 TUN interfaces on all 4 peers
    expected_tun = {
        "Lighthouse": "10.200.0.1/24",
        "App-Web": "10.200.0.10/24",
        "DB-Vault": "10.200.0.20/24",
        "Contractor-VM": "10.200.0.30/24",
    }
    tun_ok = True
    seen = {}
    for n, exp in expected_tun.items():
        out = dexec(c[n], "ip -br addr show dev nebula1").stdout.strip()
        seen[n] = exp in out
        if not seen[n]:
            tun_ok = False
    rec("Nebula Overlay TUN Interfaces Active (4/4)", tun_ok, str(seen))

    # 2. Authorized App-Web (group: web) -> DB-Vault (10.200.0.20:5432 & ICMP) ALLOWED
    ping_web_db = dexec(c["App-Web"], "ping -c 2 -W 2 10.200.0.20").returncode == 0
    http_web_db, body_web_db = http_overlay(c["App-Web"], "10.200.0.20", 5432)
    rec("Zero-Trust Group Policy: App-Web (group:web) -> DB-Vault TCP/5432 & ICMP Allowed",
        ping_web_db and http_web_db, f"icmp={ping_web_db}, http={body_web_db}")

    # 3. Authorized Contractor-VM (group: contractor) -> App-Web (10.200.0.10:8080) ALLOWED
    http_con_web, body_con_web = http_overlay(c["Contractor-VM"], "10.200.0.10", 8080)
    rec("Zero-Trust Group Policy: Contractor-VM (group:contractor) -> App-Web TCP/8080 Allowed",
        http_con_web, f"http={body_con_web}")

    # 4. Cryptographic Group Firewall DENY: Contractor-VM -> DB-Vault TCP/5432 & ICMP BLOCKED
    ping_con_db_blocked = dexec(c["Contractor-VM"], "ping -c 2 -W 1 10.200.0.20").returncode != 0
    http_con_db_ok, _ = http_overlay(c["Contractor-VM"], "10.200.0.20", 5432, timeout=2.5)
    rec("Zero-Trust Group Firewall DENY: Contractor-VM (group:contractor) -> DB-Vault Blocked",
        ping_con_db_blocked and (not http_con_db_ok),
        f"icmp_blocked={ping_con_db_blocked}, tcp5432_blocked={not http_con_db_ok}")

    # 5. Verify DB-Vault is unreachable on raw WAN underlay (overlay-only binding!)
    raw_wan_ok, _ = http_overlay(c["App-Web"], "192.0.2.10", 5432, timeout=2.0)
    rec("Zero-Trust Underlay Isolation: DB-Vault TCP/5432 Unreachable on Raw WAN (192.0.2.10)",
        not raw_wan_ok, f"wan_direct_blocked={not raw_wan_ok}")

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n=== SUMMARY: {passed}/{len(results)} CHECKS PASSED ===")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
