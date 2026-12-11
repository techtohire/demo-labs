#!/usr/bin/env python3
"""Seed baseline synthetic RFC 5737 Infra inventory into Infrahub (127.0.0.1:8000)."""
from __future__ import annotations

import os
from infrahub_sdk import Config, InfrahubClientSync


def main() -> None:
    address = os.environ.get("INFRAHUB_ADDRESS", "http://127.0.0.1:8000")
    token = os.environ.get("INFRAHUB_API_TOKEN", "")
    cfg = Config(address=address, api_token=token) if token else Config(
        address=address,
        username=os.environ.get("INFRAHUB_USERNAME", "admin"),
        password=os.environ.get("INFRAHUB_PASSWORD", "infrahub"),
    )
    client = InfrahubClientSync(config=cfg)

    sites_spec = [
        {"name": "lab-dc1", "region": "us-west-lab", "description": "Primary lab data center"},
        {"name": "lab-branch1", "region": "us-east-lab", "description": "Remote lab branch office"},
    ]
    sites = {}
    for s in sites_spec:
        obj = client.create(kind="InfraSite", data=s)
        obj.save(allow_upsert=True)
        sites[s["name"]] = obj
        print(f"Site ready: {s['name']} ({s['region']})")

    devices_spec = [
        {
            "hostname": "core-rtr-01.lab.internal",
            "mgmt_ip": "192.0.2.10/32",
            "role": "core-router",
            "platform": "Cisco IOS-XE 17.9",
            "local_asn": 65100,
            "status": "active",
            "site": sites["lab-dc1"],
        },
        {
            "hostname": "core-rtr-02.lab.internal",
            "mgmt_ip": "192.0.2.11/32",
            "role": "core-router",
            "platform": "Cisco IOS-XE 17.9",
            "local_asn": 65100,
            "status": "active",
            "site": sites["lab-dc1"],
        },
        {
            "hostname": "edge-fw-01.lab.internal",
            "mgmt_ip": "198.51.100.10/32",
            "role": "edge-firewall",
            "platform": "PAN-OS 11.1",
            "local_asn": 65101,
            "status": "active",
            "site": sites["lab-dc1"],
        },
        {
            "hostname": "wan-rtr-01.lab.internal",
            "mgmt_ip": "203.0.113.10/32",
            "role": "wan-router",
            "platform": "FRRouting 10.0",
            "local_asn": 65200,
            "status": "active",
            "site": sites["lab-branch1"],
        },
    ]
    devices = {}
    for d in devices_spec:
        obj = client.create(kind="InfraDevice", data=d)
        obj.save(allow_upsert=True)
        devices[d["hostname"]] = obj
        print(f"Device ready: {d['hostname']}  mgmt={d['mgmt_ip']}  ASN={d['local_asn']}")

    interfaces_spec = [
        {"name": "Loopback0", "ip_prefix": "192.0.2.10/32", "description": "Router-ID", "enabled": True, "device": devices["core-rtr-01.lab.internal"]},
        {"name": "GigabitEthernet0/0", "ip_prefix": "192.0.2.1/30", "vlan": 100, "description": "Core uplink to core-rtr-02", "enabled": True, "device": devices["core-rtr-01.lab.internal"]},
        {"name": "GigabitEthernet0/1", "ip_prefix": "198.51.100.1/30", "vlan": 200, "description": "Transit to edge-fw-01", "enabled": True, "device": devices["core-rtr-01.lab.internal"]},
        {"name": "Loopback0", "ip_prefix": "192.0.2.11/32", "description": "Router-ID", "enabled": True, "device": devices["core-rtr-02.lab.internal"]},
        {"name": "Ethernet1/1", "ip_prefix": "198.51.100.2/30", "vlan": 200, "description": "Inside transit to core-rtr-01", "enabled": True, "device": devices["edge-fw-01.lab.internal"]},
        {"name": "eth0", "ip_prefix": "203.0.113.1/30", "vlan": 300, "description": "WAN uplink to lab-dc1", "enabled": True, "device": devices["wan-rtr-01.lab.internal"]},
    ]
    for itf in interfaces_spec:
        obj = client.create(kind="InfraInterface", data=itf)
        obj.save()
    print(f"Interfaces created: {len(interfaces_spec)}")

    bgp_spec = [
        {"name": "core1-to-core2-ibgp", "peer_ip": "192.0.2.11", "remote_asn": 65100, "description": "iBGP core mesh", "device": devices["core-rtr-01.lab.internal"]},
        {"name": "core1-to-edgefw-ebgp", "peer_ip": "198.51.100.2", "remote_asn": 65101, "description": "eBGP to edge firewall", "device": devices["core-rtr-01.lab.internal"]},
        {"name": "wan1-to-dc1-ebgp", "peer_ip": "203.0.113.2", "remote_asn": 65100, "description": "WAN eBGP primary", "device": devices["wan-rtr-01.lab.internal"]},
    ]
    for b in bgp_spec:
        obj = client.create(kind="InfraBgpSession", data=b)
        obj.save(allow_upsert=True)
    print(f"BGP sessions ready: {len(bgp_spec)}")


if __name__ == "__main__":
    main()
