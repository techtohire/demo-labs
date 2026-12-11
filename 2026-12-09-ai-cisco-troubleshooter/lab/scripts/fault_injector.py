#!/usr/bin/env python3
"""Inject realistic faults into our live 4-node GNS3 Cisco lab for AI troubleshooting demos."""
from __future__ import annotations

import argparse
from cisco_mcp_tools import _connect


def fault_bgp() -> None:
    print("Injecting Fault 1: Misconfigured BGP remote-as (65299 instead of 65200) on core-rtr-01...")
    with _connect("192.0.2.11") as r1:
        r1.send_config_set(
            [
                "router bgp 65100",
                " no neighbor 198.51.100.2 remote-as 65200",
                " neighbor 198.51.100.2 remote-as 65299",
                "exit",
            ],
            cmd_verify=False,
        )
        print(r1.send_command("show ip bgp summary"))


def fault_trunk() -> None:
    print("Injecting Fault 2: Pruning VLANs 200 and 300 from 802.1Q trunk Gi0/3 on dist-sw-01...")
    with _connect("192.0.2.21") as sw1:
        sw1.send_config_set(
            [
                "interface GigabitEthernet0/3",
                " switchport trunk allowed vlan 100",
                "exit",
            ],
            cmd_verify=False,
        )
        print(sw1.send_command("show interfaces trunk"))


def fault_acl() -> None:
    print("Injecting Fault 3: Rogue inbound ACL ROGUE_BLOCK on core-rtr-02 Gi0/1 blocking Loopback0 (203.0.113.2)...")
    with _connect("192.0.2.12") as r2:
        r2.send_config_set(
            [
                "ip access-list extended ROGUE_BLOCK",
                " deny icmp any host 203.0.113.2",
                " permit ip any any",
                "exit",
                "interface GigabitEthernet0/1",
                " ip access-group ROGUE_BLOCK in",
                "exit",
            ],
            cmd_verify=False,
        )
    with _connect("192.0.2.11") as r1:
        print("Live ping test from core-rtr-01 Loopback0 -> 203.0.113.2 (expect 0%):")
        print(r1.send_command("ping 203.0.113.2 source Loopback0 repeat 3"))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("fault", choices=["bgp", "trunk", "acl"])
    args = p.parse_args()
    {"bgp": fault_bgp, "trunk": fault_trunk, "acl": fault_acl}[args.fault]()


if __name__ == "__main__":
    main()
