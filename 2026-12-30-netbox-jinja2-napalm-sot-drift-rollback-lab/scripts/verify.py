#!/usr/bin/env python3
"""
Automated Verification Script for Build #4:
  NetBox Source of Truth + Jinja2 + NAPALM (Arista cEOS 4.37.0F) Drift Detection & Rollback

Usage:
    NETBOX_URL=http://127.0.0.1:8010 NETBOX_TOKEN=<token> ROUTER_HOST=<edge1_ip> python3 scripts/verify.py
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PFX = os.environ.get("CLAB_PREFIX", "clab-ag-netbox-napalm")


def run(cmd: list[str], env=None):
    return subprocess.run(cmd, text=True, capture_output=True, env=env)


def main():
    env = os.environ.copy()
    if not env.get("NETBOX_TOKEN") or not env.get("ROUTER_HOST"):
        print("FAIL: Set NETBOX_TOKEN and ROUTER_HOST env vars before running verify.py.")
        sys.exit(1)

    checks = []
    # 1. Verify Loopback10 configured on Arista-Edge-1
    p1 = run(["docker", "exec", f"{PFX}-arista-edge-1", "FastCli", "-p", "15", "-c", "show running-config interfaces Loopback10"])
    checks.append(("Arista-Edge-1 Loopback10 matches NetBox intent (NETBOX-MANAGED-SERVICE-VIP, 10.60.100.1/32)", "NETBOX-MANAGED-SERVICE-VIP" in p1.stdout and "10.60.100.1/32" in p1.stdout and "shutdown" not in p1.stdout.lower().replace("no shutdown", "")))

    # 2. Verify Arista-Edge-2 learned 10.60.100.1/32 via eBGP
    p2 = run(["docker", "exec", f"{PFX}-arista-edge-2", "FastCli", "-p", "15", "-c", "show ip route bgp"])
    checks.append(("Arista-Edge-2 learned 10.60.100.1/32 via eBGP from Arista-Edge-1", "10.60.100.1/32" in p2.stdout))

    # 3. Verify Host-2 pings 10.60.100.1 with 0% loss
    p3 = run(["docker", "exec", f"{PFX}-host-2", "ping", "-c", "3", "-W", "2", "10.60.100.1"])
    checks.append(("Host-2 end-to-end ping to NetBox VIP 10.60.100.1 (0% loss)", p3.returncode == 0 and "0% packet loss" in p3.stdout))

    # 4. Verify sot_sync.py --check returns exit 0 (IN_SYNC)
    p4 = run([sys.executable, str(ROOT / "scripts" / "sot_sync.py"), "--device", "Arista-Edge-1", "--check"], env=env)
    checks.append(("NAPALM sot_sync.py --check returns exit 0 (IN_SYNC, 0 diff)", p4.returncode == 0))

    passed = sum(1 for _, ok in checks if ok)
    for label, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}: {label}")
    print(f"SUMMARY: {passed}/{len(checks)} PASS")
    sys.exit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
