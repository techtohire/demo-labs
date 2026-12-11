#!/usr/bin/env python3
"""Stage a Git-style branch change for the 4 Cisco GNS3 devices in Infrahub."""
from __future__ import annotations

import argparse
import os
import sys
from infrahub_sdk import Config, InfrahubClientSync


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--branch", required=True)
    p.add_argument("--duplicate-vlan-test", action="store_true")
    args = p.parse_args()

    client = InfrahubClientSync(
        config=Config(
            address=os.environ.get("INFRAHUB_ADDRESS", "http://127.0.0.1:8000"),
            username=os.environ.get("INFRAHUB_USERNAME", "admin"),
            password=os.environ.get("INFRAHUB_PASSWORD", "infrahub"),
        )
    )

    if args.duplicate_vlan_test:
        print(f"Testing intentional duplicate VLAN ID 100 on branch '{args.branch}'...")
        bad = client.create(
            kind="CiscoVlan",
            branch=args.branch,
            data={"vlan_id": 100, "name": "CONFLICT_VLAN", "description": "Should be rejected"},
        )
        try:
            bad.save()
            print("UNEXPECTED: duplicate VLAN 100 accepted!")
            sys.exit(1)
        except Exception as exc:
            print(f"EXPECTED CONSTRAINT FAILURE:\n{exc}")
            return

    dist = client.get(kind="CiscoDevice", hostname__value="dist-sw-01", branch=args.branch)
    acc = client.get(kind="CiscoDevice", hostname__value="access-sw-01", branch=args.branch)
    r1 = client.get(kind="CiscoDevice", hostname__value="core-rtr-01", branch=args.branch)

    # 1. Add VLAN 300 (NETOPS_MGMT) to both Cisco switches
    v300 = client.create(
        kind="CiscoVlan",
        branch=args.branch,
        data={
            "vlan_id": 300,
            "name": "NETOPS_MGMT",
            "description": "Dedicated NetOps automation VLAN",
            "devices": [dist, acc],
        },
    )
    v300.save(allow_upsert=True)
    print(f"Staged on '{args.branch}': VLAN 300 (NETOPS_MGMT) on dist-sw-01 & access-sw-01")

    # 2. Add Loopback10 (203.0.113.10/32) on core-rtr-01 and advertise via eBGP
    lo10 = client.create(
        kind="CiscoInterface",
        branch=args.branch,
        data={
            "name": "Loopback10",
            "ip_address": "203.0.113.10",
            "netmask": "255.255.255.255",
            "switchport_mode": "routed",
            "description": "NetOps telemetry service VIP",
            "enabled": True,
            "device": r1,
        },
    )
    lo10.save()

    bgp_adv = client.create(
        kind="CiscoBgpSession",
        branch=args.branch,
        data={
            "name": "core1-adv-loopback10",
            "peer_ip": "198.51.100.2",
            "remote_asn": 65200,
            "advertise_network": "203.0.113.10",
            "advertise_mask": "255.255.255.255",
            "description": "eBGP peer core-rtr-02",
            "device": r1,
        },
    )
    bgp_adv.save(allow_upsert=True)
    print(f"Staged on '{args.branch}': Loopback10 (203.0.113.10/32) + eBGP advertisement on core-rtr-01")


if __name__ == "__main__":
    main()
