#!/usr/bin/env python3
"""Live Cisco config drift injection, detection against Infrahub main, and auto-remediation."""
from __future__ import annotations

import argparse
import os
import re
from sync_to_cisco import connect, fetch_devices


def inject_drift() -> None:
    print("Simulating unauthorized manual CLI edits on live Cisco devices...")
    with connect("192.0.2.21") as sw:
        sw.send_config_set(
            [
                "vlan 666",
                " name ROGUE_TEMP",
                "exit",
                "interface GigabitEthernet0/3",
                " description TEMP_MANUAL_HACK",
                "exit",
            ],
            cmd_verify=False,
        )
    print("  [DRIFT INJECTED] dist-sw-01: added rogue VLAN 666 (ROGUE_TEMP) & changed Gi0/3 description")

    with connect("192.0.2.11") as rtr:
        rtr.send_config_set(
            [
                "interface GigabitEthernet0/1",
                " description UNAPPROVED_HOTFIX",
                "exit",
            ],
            cmd_verify=False,
        )
    print("  [DRIFT INJECTED] core-rtr-01: changed Gi0/1 description to UNAPPROVED_HOTFIX")


def check_drift(branch: str, remediate: bool = False) -> int:
    devices = fetch_devices(branch)
    drift_count = 0
    print(f"=== Live Drift Audit: Real Cisco IOS vs Infrahub '{branch}' ===")
    for dev in devices:
        host = dev["hostname"]["value"]
        ip = dev["mgmt_ip"]["value"]
        role = dev["role"]["value"]
        intended_vlans = {e["node"]["vlan_id"]["value"]: e["node"]["name"]["value"] for e in dev["vlans"]["edges"]}
        intended_descs = {
            e["node"]["name"]["value"]: (e["node"]["description"]["value"] or "")
            for e in dev["interfaces"]["edges"]
        }

        with connect(ip) as conn:
            dev_drifts: list[str] = []
            fix_cmds: list[str] = []

            if "switch" in role:
                vout = conn.send_command("show vlan brief")
                live_vlans = {}
                for ln in vout.splitlines():
                    m = re.match(r"^(\d+)\s+(\S+)\s+active", ln.strip())
                    if m:
                        vid = int(m.group(1))
                        if vid not in (1, 1002, 1003, 1004, 1005):
                            live_vlans[vid] = m.group(2)
                for vid, vname in sorted(live_vlans.items()):
                    if vid not in intended_vlans:
                        dev_drifts.append(f"ROGUE VLAN {vid} ({vname}) not in Infrahub!")
                        fix_cmds.append(f"no vlan {vid}")
                for vid, vname in sorted(intended_vlans.items()):
                    if live_vlans.get(vid) != vname:
                        dev_drifts.append(f"MISSING/MISMATCH VLAN {vid} (want {vname}, got {live_vlans.get(vid)})")
                        fix_cmds += [f"vlan {vid}", f" name {vname}", "exit"]

            # Check interface descriptions
            for itf_name, want_desc in sorted(intended_descs.items()):
                if not want_desc:
                    continue
                out = conn.send_command(f"show running-config interface {itf_name}")
                m = re.search(r"^\s*description\s+(.+)$", out, re.M)
                got_desc = m.group(1).strip() if m else "(none)"
                if got_desc != want_desc:
                    dev_drifts.append(f"{itf_name} description drift: live='{got_desc}' vs Infrahub='{want_desc}'")
                    fix_cmds += [f"interface {itf_name}", f" description {want_desc}", "exit"]

            if not dev_drifts:
                print(f"  [CLEAN]  {host:14} ({ip}) — 100% matches Infrahub '{branch}'")
            else:
                drift_count += len(dev_drifts)
                print(f"  [DRIFT]  {host:14} ({ip}) — {len(dev_drifts)} deviation(s):")
                for d in dev_drifts:
                    print(f"           * {d}")
                if remediate and fix_cmds:
                    conn.send_config_set(fix_cmds, cmd_verify=False)
                    conn.save_config()
                    print(f"           -> [REMEDIATED + SAVED] restored {host} to Infrahub '{branch}'")

    print(f"=== Total drift items: {drift_count} ===")
    return drift_count


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--branch", default="main")
    p.add_argument("--inject", action="store_true")
    p.add_argument("--remediate", action="store_true")
    args = p.parse_args()
    if args.inject:
        inject_drift()
    else:
        check_drift(args.branch, remediate=args.remediate)


if __name__ == "__main__":
    main()
