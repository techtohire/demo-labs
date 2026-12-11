#!/usr/bin/env python3
"""Stage a network change on a named Infrahub branch (with optional duplicate-IP failure test)."""
from __future__ import annotations

import argparse
import os
import sys
from infrahub_sdk import Config, InfrahubClientSync


def get_client() -> InfrahubClientSync:
    address = os.environ.get("INFRAHUB_ADDRESS", "http://127.0.0.1:8000")
    token = os.environ.get("INFRAHUB_API_TOKEN", "")
    cfg = Config(address=address, api_token=token) if token else Config(
        address=address,
        username=os.environ.get("INFRAHUB_USERNAME", "admin"),
        password=os.environ.get("INFRAHUB_PASSWORD", "infrahub"),
    )
    return InfrahubClientSync(config=cfg)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--branch", required=True)
    p.add_argument("--duplicate-ip-test", action="store_true")
    args = p.parse_args()
    client = get_client()

    site = client.get(kind="InfraSite", name__value="lab-branch1", branch=args.branch)

    if args.duplicate_ip_test:
        print(f"Attempting intentional duplicate mgmt_ip (192.0.2.10/32) on branch '{args.branch}'...")
        bad = client.create(
            kind="InfraDevice",
            branch=args.branch,
            data={
                "hostname": "branch-rtr-01.lab.internal",
                "mgmt_ip": "192.0.2.10/32",  # collision with core-rtr-01!
                "role": "branch-router",
                "platform": "FRRouting 10.0",
                "local_asn": 65210,
                "status": "planned",
                "site": site,
            },
        )
        try:
            bad.save()
            print("UNEXPECTED: duplicate mgmt_ip was accepted!")
            sys.exit(1)
        except Exception as exc:
            print(f"EXPECTED CONSTRAINT FAILURE:\n{exc}")
            return

    dev = client.create(
        kind="InfraDevice",
        branch=args.branch,
        data={
            "hostname": "branch-rtr-01.lab.internal",
            "mgmt_ip": "203.0.113.20/32",
            "role": "branch-router",
            "platform": "FRRouting 10.0",
            "local_asn": 65210,
            "status": "active",
            "maintenance_window": "Sat 03:00-05:00 UTC",
            "site": site,
        },
    )
    dev.save(allow_upsert=True)
    print(f"Created on branch '{args.branch}': branch-rtr-01.lab.internal (203.0.113.20/32, ASN 65210)")

    itf = client.create(
        kind="InfraInterface",
        branch=args.branch,
        data={
            "name": "eth0",
            "ip_prefix": "203.0.113.21/30",
            "vlan": 310,
            "description": "Branch WAN uplink to wan-rtr-01",
            "enabled": True,
            "device": dev,
        },
    )
    itf.save()

    bgp = client.create(
        kind="InfraBgpSession",
        branch=args.branch,
        data={
            "name": "branch1-to-wan1-ebgp",
            "peer_ip": "203.0.113.22",
            "remote_asn": 65200,
            "max_prefixes": 250,
            "description": "Branch eBGP uplink with prefix limit",
            "device": dev,
        },
    )
    bgp.save(allow_upsert=True)
    print(f"Created uplink interface eth0 and eBGP peer 203.0.113.22 (max_prefixes=250) on '{args.branch}'")


if __name__ == "__main__":
    main()
