#!/usr/bin/env python3
"""Automated end-to-end verification for the Trivy DevSecOps Network Gate GNS3 lab.

Tests:
  1. Network segmentation: Direct Dev-Workstation -> Prod-Server deploy is BLOCKED by Router-FW
  2. Dev-Workstation uploads v1-insecure.tar.gz to Git-Artifact-Srv -> Trivy-Gate BLOCKS promotion with HIGH/CRITICAL IaC findings
  3. Dev-Workstation uploads v1-hardened.tar.gz to Git-Artifact-Srv -> Trivy-Gate PASSES (0 HIGH/CRITICAL) & promotes to Prod-Server
  4. Prod-Server confirms active deployed release is 'v1-hardened'

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
"""
import json
import os
import subprocess
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-trivy-devsecops-network-gate")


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


def main():
    pid, c = get_containers()
    results = []

    def rec(name: str, ok: bool, detail: str):
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        results.append((name, ok, detail))

    print(f"=== Verifying {PROJECT_NAME} ({pid}) ===\n")

    # 1. Verify Router-FW blocks direct Dev -> Prod bypass
    bypass = dexec(
        c["Dev-Workstation"],
        "python3 -c \"import urllib.request; urllib.request.urlopen('http://10.70.30.10:9000/', timeout=2)\"",
    )
    rec("Zone Firewall Segmentation: Direct Dev -> Prod Bypass Blocked", bypass.returncode != 0,
        f"blocked_as_expected={bypass.returncode != 0}")

    # 2. Dev uploads v1-insecure.tar.gz -> Trivy-Gate scans and BLOCKS promotion
    up1 = dexec(
        c["Dev-Workstation"],
        "python3 -c \"import urllib.request, pathlib; d=pathlib.Path('/opt/releases/v1-insecure.tar.gz').read_bytes(); "
        "r=urllib.request.Request('http://10.70.20.10:8080/v1-insecure.tar.gz', data=d, method='PUT'); "
        "print(urllib.request.urlopen(r, timeout=5).read().decode().strip())\"",
    )
    gate1 = dexec(c["Trivy-Gate"], "python3 /opt/trivy-gate/trivy_gate_pipeline.py v1-insecure")
    print(gate1.stdout.strip())
    gate1_blocked = gate1.returncode != 0 and "[GATE BLOCKED]" in gate1.stdout
    rec("Trivy Security Gate BLOCKS Insecure IaC Release (v1-insecure)", up1.returncode == 0 and gate1_blocked,
        f"upload={up1.stdout.strip()}, gate_blocked={gate1_blocked}")

    # Confirm Prod-Server still has NO release deployed
    prod_mid = json.loads(dexec(c["Prod-Server"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:9000/').read().decode())\"").stdout)
    rec("Prod-Server Protected After Blocked Gate", prod_mid.get("release") == "none", f"prod_state={prod_mid}")

    # 3. Dev uploads v1-hardened.tar.gz -> Trivy-Gate PASSES & promotes to Prod-Server
    up2 = dexec(
        c["Dev-Workstation"],
        "python3 -c \"import urllib.request, pathlib; d=pathlib.Path('/opt/releases/v1-hardened.tar.gz').read_bytes(); "
        "r=urllib.request.Request('http://10.70.20.10:8080/v1-hardened.tar.gz', data=d, method='PUT'); "
        "print(urllib.request.urlopen(r, timeout=5).read().decode().strip())\"",
    )
    gate2 = dexec(c["Trivy-Gate"], "python3 /opt/trivy-gate/trivy_gate_pipeline.py v1-hardened")
    print(gate2.stdout.strip())
    gate2_passed = gate2.returncode == 0 and "[GATE PASSED]" in gate2.stdout
    rec("Trivy Security Gate PASSES & Promotes Hardened Release (v1-hardened)", up2.returncode == 0 and gate2_passed,
        f"upload={up2.stdout.strip()}, gate_passed={gate2_passed}")

    # 4. Confirm Prod-Server now serves v1-hardened
    prod_after = json.loads(dexec(c["Prod-Server"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:9000/').read().decode())\"").stdout)
    rec("Prod-Server Verified Running Promoted Hardened Release",
        prod_after.get("release") == "v1-hardened" and prod_after.get("trivy_gate") == "PASSED",
        f"prod_state={prod_after}")

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n=== SUMMARY: {passed}/{len(results)} CHECKS PASSED ===")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
