#!/usr/bin/env python3
"""
Push router configurations to vyos-r1, frr-core, and vyos-r2 over SSH
and verify OSPF, eBGP, routes, loopback/client reachability, and SSH listen addresses.

Intended to run on `ci` (`10.20.0.50`). Uses Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from ssh_util import (
    push_frr_dir,
    push_vyos_set_file,
    resolve_devices_root,
    run_vyos_op,
    run_vyos_shell,
    ssh_key_run,
    vyos_jump_for,
    wait_for_routing,
)


def verify_all() -> None:
    print("\n=== Verifying vyos-r1 (10.20.0.1) ===")
    for cmd in ("show ip ospf neighbor", "show ip route", "show firewall ipv4 input filter"):
        rc, out = run_vyos_op("10.20.0.1", cmd)
        print(f"--- vyos-r1: {cmd} (rc={rc}) ---")
        print(out.strip())
    rc, out = run_vyos_shell("10.20.0.1", "ss -tlnH sport = :22")
    print(f"--- vyos-r1: ss -tlnH sport = :22 (rc={rc}) ---")
    print(out.strip())

    print("\n=== Verifying frr-core (10.12.0.2) ===")
    for cmd in (
        "sudo vtysh -c 'show ip ospf neighbor'",
        "sudo vtysh -c 'show bgp ipv4 unicast summary'",
        "sudo vtysh -c 'show ip route'",
        "ss -tlnH sport = :22",
    ):
        res = ssh_key_run("10.12.0.2", "netops", cmd, check=False)
        print(f"--- frr-core: {cmd} (rc={res.returncode}) ---")
        print(res.stdout.strip())

    print("\n=== Verifying vyos-r2 (10.23.0.2) ===")
    jump = vyos_jump_for("10.23.0.2")
    for cmd in ("show bgp summary", "show ip route", "show firewall ipv4 input filter"):
        rc, out = run_vyos_op("10.23.0.2", cmd, jump_host=jump)
        print(f"--- vyos-r2: {cmd} (rc={rc}) ---")
        print(out.strip())
    rc, out = run_vyos_shell("10.23.0.2", "ss -tlnH sport = :22", jump_host=jump)
    print(f"--- vyos-r2: ss -tlnH sport = :22 (rc={rc}) ---")
    print(out.strip())

    print("\n=== Verifying loopback pings from vyos-r1 and vyos-r2 ===")
    for target in ("10.255.0.2", "10.255.0.3"):
        rc, out = run_vyos_op("10.20.0.1", f"ping {target} count 2")
        status = "OK" if rc == 0 else "FAIL"
        print(f"  vyos-r1 -> {target}: {status}")
    for target in ("10.255.0.1", "10.255.0.2"):
        rc, out = run_vyos_op("10.23.0.2", f"ping {target} count 2", jump_host=jump)
        status = "OK" if rc == 0 else "FAIL"
        print(f"  vyos-r2 -> {target}: {status}")

    print("\n=== Verifying end-to-end ping from ci (10.20.0.50) ===")
    for ip in ("10.20.0.1", "10.12.0.2", "10.255.0.2", "10.23.0.2", "10.255.0.3", "198.51.100.1"):
        res = subprocess.run(["ping", "-c", "2", "-W", "2", ip], text=True, capture_output=True)
        status = "OK" if res.returncode == 0 else "FAIL"
        print(f"  ci -> {ip}: {status}")

    print("\n=== Verifying end-to-end ping from client1 (10.20.0.10) ===")
    for ip in ("198.51.100.1", "10.255.0.3"):
        res = ssh_key_run("10.20.0.10", "netops", f"ping -c 2 -W 2 {ip}", check=False)
        status = "OK" if res.returncode == 0 else "FAIL"
        print(f"  client1 -> {ip}: {status}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Push baseline or snapshot configs to vyos-r1, frr-core, and vyos-r2."
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=SCRIPT_DIR / "baseline",
        help="Config directory to push (default: devices/baseline).",
    )
    parser.add_argument("--verify-only", action="store_true", help="Skip pushing; only verify state.")
    parser.add_argument("--skip-verify", action="store_true", help="Skip routing verification after push.")
    args = parser.parse_args()

    cfg_dir = resolve_devices_root(args.config_dir)
    if not args.verify_only:
        push_vyos_set_file("vyos-r1", "10.20.0.1", cfg_dir / "vyos-r1.set")
        time.sleep(2)
        push_frr_dir(cfg_dir / "frr-core", host="10.12.0.2", user="netops")
        time.sleep(2)
        jump = vyos_jump_for("10.23.0.2")
        push_vyos_set_file("vyos-r2", "10.23.0.2", cfg_dir / "vyos-r2.set", jump_host=jump)

    if not args.skip_verify:
        converged = wait_for_routing(max_wait=90)
        verify_all()
        if not converged:
            print("WARNING: Routing did not fully converge within timeout.", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
