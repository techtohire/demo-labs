#!/usr/bin/env python3
"""Multi-Vendor Netmiko Automation Engine (runs inside Auto-Ctrl at 10.99.0.10).

Capabilities (subcommands):
  provision   - Render Jinja2 configs from YAML inventory & push concurrently via Netmiko SSH
  collect     - Backup running configs & collect TextFSM-parsed OSPF neighbors / routes (JSON)
  drift-demo  - Inject rogue config drift on IOS-R1 & CEOS-S1, detect diff, and auto-remediate
  verify      - End-to-end PASS/FAIL verification across Cisco IOS + Arista cEOS

Usage (inside Auto-Ctrl):
    python3 /opt/netmiko-lab/scripts/netmiko_automation.py provision
    python3 /opt/netmiko-lab/scripts/netmiko_automation.py collect
    python3 /opt/netmiko-lab/scripts/netmiko_automation.py drift-demo
    python3 /opt/netmiko-lab/scripts/netmiko_automation.py verify
"""
import argparse
import concurrent.futures
import difflib
import json
import os
import pathlib
import sys
import time

import jinja2
import yaml
from netmiko import ConnectHandler

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
INV_PATH = BASE_DIR / "configs" / "inventory.yaml"
TPL_DIR = BASE_DIR / "configs" / "templates"
BACKUP_DIR = BASE_DIR / "backups"

SSH_USER = os.environ.get("LAB_SSH_USER", "netadmin")
SSH_PASS = os.environ.get("LAB_SSH_PASS", "NetmikoLab2026!")


def load_inventory():
    return yaml.safe_load(INV_PATH.read_text())


def conn_params(dev: dict):
    return {
        "device_type": dev["device_type"],
        "host": dev["mgmt_ip"],
        "username": SSH_USER,
        "password": SSH_PASS,
        "secret": SSH_PASS,
        "conn_timeout": 20,
        "auth_timeout": 20,
        "banner_timeout": 20,
    }


def render_config(hostname: str, dev: dict, globals_cfg: dict) -> list[str]:
    env = jinja2.Environment(loader=jinja2.FileSystemLoader(str(TPL_DIR)), trim_blocks=True, lstrip_blocks=True)
    tpl = env.get_template(f"{dev['device_type']}.j2")
    rendered = tpl.render(hostname=hostname, dev=dev, globals=globals_cfg)
    return [line for line in rendered.splitlines() if line.strip() and not line.strip().startswith("!")]


def provision_one(hostname: str, dev: dict, globals_cfg: dict):
    cmds = render_config(hostname, dev, globals_cfg)
    with ConnectHandler(**conn_params(dev)) as conn:
        conn.enable()
        output = conn.send_config_set(cmds)
        conn.save_config()
    return hostname, len(cmds), output


def cmd_provision(inv):
    print("[+] Provisioning all 4 multi-vendor routers concurrently via Netmiko SSH...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = [
            pool.submit(provision_one, host, dev, inv["globals"])
            for host, dev in inv["devices"].items()
        ]
        for f in concurrent.futures.as_completed(futs):
            host, ncmds, _ = f.result()
            print(f"    [OK] {host:10s} provisioned ({ncmds} config lines pushed & saved)")


def collect_one(hostname: str, dev: dict):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    with ConnectHandler(**conn_params(dev)) as conn:
        conn.enable()
        running = conn.send_command("show running-config")
        (BACKUP_DIR / f"{hostname}.cfg").write_text(running)
        ospf_parsed = conn.send_command("show ip ospf neighbor", use_textfsm=True)
        if not isinstance(ospf_parsed, list):
            ospf_parsed = []
        ospf_routes = conn.send_command("show ip route ospf")
    return {
        "hostname": hostname,
        "device_type": dev["device_type"],
        "mgmt_ip": dev["mgmt_ip"],
        "ospf_neighbors": ospf_parsed,
        "ospf_routes_raw": ospf_routes.strip(),
        "backup_bytes": len(running),
    }


def cmd_collect(inv):
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(collect_one, h, d): h for h, d in inv["devices"].items()}
        for f in concurrent.futures.as_completed(futs):
            info = f.result()
            results[info["hostname"]] = info
    print(json.dumps(results, indent=2))
    return results


def check_compliance(hostname: str, dev: dict, globals_cfg: dict):
    expected_ntp = f"ntp server {globals_cfg['ntp_server']}"
    expected_snmp = f"snmp-server community {globals_cfg['snmp_community']}"
    with ConnectHandler(**conn_params(dev)) as conn:
        conn.enable()
        running = conn.send_command("show running-config")
    issues = []
    if expected_ntp not in running:
        issues.append(f"MISSING: {expected_ntp}")
    if "192.0.2.99" in running:
        issues.append("UNAUTHORIZED ROGUE NTP SERVER: 192.0.2.99")
    if expected_snmp.lower() not in running.lower():
        issues.append(f"MISSING: {expected_snmp}")
    return issues, running


def cmd_drift_demo(inv):
    print("=== PHASE 1: INJECTING UNAUTHORIZED CONFIG DRIFT ON IOS-R1 & CEOS-S1 ===")
    targets = ["IOS-R1", "CEOS-S1"]
    before_snaps = {}
    for h in targets:
        dev = inv["devices"][h]
        with ConnectHandler(**conn_params(dev)) as conn:
            conn.enable()
            before_snaps[h] = conn.send_command("show running-config")
            conn.send_config_set([
                "ntp server 192.0.2.99",
                f"no snmp-server community {inv['globals']['snmp_community']}",
            ])
        print(f"    [!] Injected rogue NTP (192.0.2.99) & removed SNMP community on {h}")

    print("\n=== PHASE 2: AUTOMATED GOLDEN-CONFIG DRIFT DETECTION ===")
    drift_detected = {}
    for h in targets:
        issues, drifted = check_compliance(h, inv["devices"][h], inv["globals"])
        drift_detected[h] = issues
        print(f"    [DRIFT] {h}: {issues}")
        diff_lines = [
            l for l in difflib.unified_diff(
                before_snaps[h].splitlines(),
                drifted.splitlines(),
                fromfile=f"{h}-golden",
                tofile=f"{h}-drifted",
                n=0,
            )
            if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))
        ]
        for dl in diff_lines[:6]:
            print(f"            {dl}")

    print("\n=== PHASE 3: AUTOMATED NETMIKO REMEDIATION ===")
    for h in targets:
        dev = inv["devices"][h]
        snmp_cmd = (
            f"snmp-server community {inv['globals']['snmp_community']} RO"
            if dev["device_type"] == "cisco_ios"
            else f"snmp-server community {inv['globals']['snmp_community']} ro"
        )
        with ConnectHandler(**conn_params(dev)) as conn:
            conn.enable()
            conn.send_config_set([
                "no ntp server 192.0.2.99",
                f"ntp server {inv['globals']['ntp_server']}",
                snmp_cmd,
            ])
            conn.save_config()
        issues_after, _ = check_compliance(h, dev, inv["globals"])
        print(f"    [REMEDIATED] {h}: remaining_issues={issues_after}")
        if issues_after:
            raise RuntimeError(f"Remediation failed on {h}: {issues_after}")
    return drift_detected


def cmd_verify(inv):
    results = []

    def rec(name, ok, detail):
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        results.append((name, ok, detail))

    # 1. Provision & wait for OSPF convergence
    cmd_provision(inv)
    print("[+] Waiting 18s for multi-vendor OSPF Area 0 convergence...")
    time.sleep(18)

    # 2. Collect structured TextFSM OSPF neighbors + backups across all 4 routers
    collected = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = {pool.submit(collect_one, h, d): h for h, d in inv["devices"].items()}
        for f in concurrent.futures.as_completed(futs):
            info = f.result()
            collected[info["hostname"]] = info

    rec(
        "Netmiko Multi-Vendor SSH Access & Config Backup (4/4)",
        len(collected) == 4 and all(v["backup_bytes"] > 200 for v in collected.values()),
        ", ".join(f"{h}={v['backup_bytes']}B" for h, v in sorted(collected.items())),
    )

    # 3. Verify every router has 2 FULL OSPF neighbors parsed via TextFSM
    nbr_counts = {}
    all_full = True
    for h, info in sorted(collected.items()):
        nbrs = info["ospf_neighbors"]
        full_nbrs = [n for n in nbrs if "FULL" in str(n.get("state", "")).upper()]
        nbr_counts[h] = len(full_nbrs)
        if len(full_nbrs) < 2:
            all_full = False
    rec(
        "OSPF Area 0 Full Ring Adjacencies (TextFSM Parsed)",
        all_full,
        f"FULL neighbors per router: {nbr_counts}",
    )

    # 4. Cross-vendor end-to-end loopback pings (IOS-R1 -> CEOS-S2 & CEOS-S1 -> IOS-R2)
    with ConnectHandler(**conn_params(inv["devices"]["IOS-R1"])) as conn:
        conn.enable()
        p1 = conn.send_command("ping 10.255.0.22 source Loopback0 repeat 5")
    ping1_ok = "Success rate is 100 percent" in p1 or "!!!!" in p1

    with ConnectHandler(**conn_params(inv["devices"]["CEOS-S1"])) as conn:
        conn.enable()
        p2 = conn.send_command("ping 10.255.0.12 source Loopback0 repeat 5")
    ping2_ok = " 0% packet loss" in p2 or "5 received" in p2 or "4 received" in p2

    rec(
        "Cross-Vendor Loopback Reachability (IOS-R1 -> CEOS-S2 & CEOS-S1 -> IOS-R2)",
        ping1_ok and ping2_ok,
        f"IOS-R1->10.255.0.22={ping1_ok}, CEOS-S1->10.255.0.12={ping2_ok}",
    )

    # 5. Live drift injection -> detection -> remediation
    drift = cmd_drift_demo(inv)
    drift_ok = all(len(v) >= 2 for v in drift.values())
    rec(
        "Automated Golden-Config Drift Detection & Remediation (Cisco + Arista)",
        drift_ok,
        f"Detected & remediated {sum(len(v) for v in drift.values())} policy violations across IOS-R1 & CEOS-S1",
    )

    # Save structured TextFSM summary
    (BACKUP_DIR / "ospf-textfsm-summary.json").write_text(
        json.dumps({h: info["ospf_neighbors"] for h, info in sorted(collected.items())}, indent=2)
    )

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n=== SUMMARY: {passed}/{len(results)} CHECKS PASSED ===")
    sys.exit(0 if passed == len(results) else 1)


def main():
    parser = argparse.ArgumentParser(description="Netmiko Multi-Vendor Automation Engine")
    parser.add_argument("action", choices=["provision", "collect", "drift-demo", "verify"])
    args = parser.parse_args()
    inv = load_inventory()

    if args.action == "provision":
        cmd_provision(inv)
    elif args.action == "collect":
        cmd_collect(inv)
    elif args.action == "drift-demo":
        cmd_drift_demo(inv)
    elif args.action == "verify":
        cmd_verify(inv)


if __name__ == "__main__":
    main()
