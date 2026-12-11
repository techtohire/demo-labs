#!/usr/bin/env python3
"""Query Infrahub GraphQL on any branch, generate Cisco IOS configs, and dry-run or push via Netmiko SSH."""
from __future__ import annotations

import argparse
import json
import os
import urllib.request
from netmiko import ConnectHandler

QUERY = """
query CiscoFleet {
  CiscoDevice {
    edges {
      node {
        hostname { value }
        mgmt_ip { value }
        role { value }
        platform { value }
        local_asn { value }
        loopback_ip { value }
        vlans {
          edges {
            node {
              vlan_id { value }
              name { value }
            }
          }
        }
        interfaces {
          edges {
            node {
              name { value }
              ip_address { value }
              netmask { value }
              switchport_mode { value }
              access_vlan { value }
              description { value }
              enabled { value }
            }
          }
        }
        bgp_sessions {
          edges {
            node {
              name { value }
              peer_ip { value }
              remote_asn { value }
              advertise_network { value }
              advertise_mask { value }
              description { value }
            }
          }
        }
      }
    }
  }
}
"""


def fetch_devices(branch: str) -> list[dict]:
    addr = os.environ.get("INFRAHUB_ADDRESS", "http://127.0.0.1:8000").rstrip("/")
    req = urllib.request.Request(
        f"{addr}/graphql/{branch}",
        data=json.dumps({"query": QUERY}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return [e["node"] for e in payload["data"]["CiscoDevice"]["edges"]]


def build_ios_commands(dev: dict) -> list[str]:
    cmds: list[str] = []
    role = dev["role"]["value"]
    is_sw = "switch" in role

    # VLANs first (switches)
    vlans = sorted(
        [e["node"] for e in dev["vlans"]["edges"]],
        key=lambda v: v["vlan_id"]["value"],
    )
    for v in vlans:
        cmds.append(f"vlan {v['vlan_id']['value']}")
        cmds.append(f" name {v['name']['value']}")
        cmds.append("exit")

    # Interfaces
    itfs = sorted(
        [e["node"] for e in dev["interfaces"]["edges"]],
        key=lambda i: i["name"]["value"],
    )
    for it in itfs:
        name = it["name"]["value"]
        mode = it["switchport_mode"]["value"]
        cmds.append(f"interface {name}")
        if it["description"]["value"]:
            cmds.append(f" description {it['description']['value']}")
        if is_sw and not name.lower().startswith("loopback"):
            if mode == "routed":
                cmds.append(" no switchport")
                if it["ip_address"]["value"] and it["netmask"]["value"]:
                    cmds.append(f" ip address {it['ip_address']['value']} {it['netmask']['value']}")
            elif mode == "trunk":
                cmds.append(" switchport trunk encapsulation dot1q")
                cmds.append(" switchport mode trunk")
            elif mode == "access":
                cmds.append(" switchport mode access")
                if it["access_vlan"]["value"]:
                    cmds.append(f" switchport access vlan {it['access_vlan']['value']}")
        else:
            if it["ip_address"]["value"] and it["netmask"]["value"]:
                cmds.append(f" ip address {it['ip_address']['value']} {it['netmask']['value']}")
        cmds.append(" no shutdown" if it["enabled"]["value"] else " shutdown")
        cmds.append("exit")

    # BGP (routers)
    asn = dev["local_asn"]["value"]
    bgps = [e["node"] for e in dev["bgp_sessions"]["edges"]]
    if asn and bgps:
        cmds.append(f"router bgp {asn}")
        if dev["loopback_ip"]["value"]:
            cmds.append(f" bgp router-id {dev['loopback_ip']['value']}")
        cmds.append(" bgp log-neighbor-changes")
        for b in bgps:
            cmds.append(f" neighbor {b['peer_ip']['value']} remote-as {b['remote_asn']['value']}")
            if b["description"]["value"]:
                cmds.append(f" neighbor {b['peer_ip']['value']} description {b['description']['value']}")
            if b["advertise_network"]["value"] and b["advertise_mask"]["value"]:
                cmds.append(f" network {b['advertise_network']['value']} mask {b['advertise_mask']['value']}")
        cmds.append("exit")

    return cmds


def connect(ip: str):
    return ConnectHandler(
        device_type="cisco_ios",
        host=ip,
        username=os.environ.get("CISCO_USER", "admin"),
        password=os.environ.get("CISCO_PASS", "<lab-password>"),
        fast_cli=False,
        conn_timeout=20,
    )


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--branch", default="main")
    p.add_argument("--apply", action="store_true", help="Push rendered configs over SSH")
    p.add_argument("--verify", action="store_true", help="Run live Cisco show commands after sync")
    p.add_argument("--device", default="", help="Optional substring filter on hostname")
    args = p.parse_args()

    devices = fetch_devices(args.branch)
    print(f"=== Infrahub GraphQL branch='{args.branch}' | {len(devices)} managed Cisco devices ===")

    for dev in devices:
        host = dev["hostname"]["value"]
        if args.device and args.device not in host:
            continue
        ip = dev["mgmt_ip"]["value"]
        role = dev["role"]["value"]
        cmds = build_ios_commands(dev)
        print(f"\n--- {host} ({ip}, {role}) | {len(cmds)} IOS commands ---")
        if not args.apply:
            for c in cmds:
                print(f"  {c}")
            continue

        with connect(ip) as conn:
            conn.send_config_set(cmds, cmd_verify=False)
            conn.save_config()
            print(f"  [PUSHED + SAVED] {host} ({ip})")
            if args.verify:
                if "router" in role:
                    print(conn.send_command("show ip interface brief | exclude unassigned"))
                    print(conn.send_command("show ip bgp summary"))
                else:
                    print(conn.send_command("show vlan brief | include active"))
                    print(conn.send_command("show interfaces description | include Gi0/"))


if __name__ == "__main__":
    main()
