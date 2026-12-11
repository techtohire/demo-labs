#!/usr/bin/env python3
"""Seed our 4 live GNS3 Cisco routers & switches into Infrahub main (RFC 5737 IPs)."""
from __future__ import annotations

import os
from infrahub_sdk import Config, InfrahubClientSync


def main() -> None:
    addr = os.environ.get("INFRAHUB_ADDRESS", "http://127.0.0.1:8000")
    client = InfrahubClientSync(
        config=Config(
            address=addr,
            username=os.environ.get("INFRAHUB_USERNAME", "admin"),
            password=os.environ.get("INFRAHUB_PASSWORD", "infrahub"),
        )
    )

    site = client.create(
        kind="CiscoSite",
        data={"name": "campus-lab-1", "region": "us-west-lab", "description": "GNS3 4-node Cisco campus lab"},
    )
    site.save(allow_upsert=True)
    print("Site ready: campus-lab-1")

    devs_spec = [
        {
            "hostname": "core-rtr-01",
            "mgmt_ip": "192.0.2.11",
            "role": "core-router",
            "platform": "Cisco IOS 15.9",
            "local_asn": 65100,
            "loopback_ip": "203.0.113.1",
            "status": "active",
            "site": site,
        },
        {
            "hostname": "core-rtr-02",
            "mgmt_ip": "192.0.2.12",
            "role": "core-router",
            "platform": "Cisco IOS 15.9",
            "local_asn": 65200,
            "loopback_ip": "203.0.113.2",
            "status": "active",
            "site": site,
        },
        {
            "hostname": "dist-sw-01",
            "mgmt_ip": "192.0.2.21",
            "role": "dist-switch",
            "platform": "Cisco IOS L2",
            "status": "active",
            "site": site,
        },
        {
            "hostname": "access-sw-01",
            "mgmt_ip": "192.0.2.22",
            "role": "access-switch",
            "platform": "Cisco IOS L2",
            "status": "active",
            "site": site,
        },
    ]
    devs = {}
    for d in devs_spec:
        obj = client.create(kind="CiscoDevice", data=d)
        obj.save(allow_upsert=True)
        devs[d["hostname"]] = obj
        print(f"Device ready: {d['hostname']:14} mgmt={d['mgmt_ip']} role={d['role']}")

    vlans_spec = [
        {"vlan_id": 100, "name": "CORP_DATA", "description": "Campus user data VLAN", "devices": [devs["dist-sw-01"], devs["access-sw-01"]]},
        {"vlan_id": 200, "name": "VOICE_LAB", "description": "IP telephony voice VLAN", "devices": [devs["dist-sw-01"], devs["access-sw-01"]]},
    ]
    for v in vlans_spec:
        obj = client.create(kind="CiscoVlan", data=v)
        obj.save(allow_upsert=True)
        print(f"VLAN ready: {v['vlan_id']} ({v['name']})")

    itfs_spec = [
        # core-rtr-01
        {"name": "Loopback0", "ip_address": "203.0.113.1", "netmask": "255.255.255.255", "switchport_mode": "routed", "description": "Core-1 BGP Router-ID", "enabled": True, "device": devs["core-rtr-01"]},
        {"name": "GigabitEthernet0/1", "ip_address": "198.51.100.1", "netmask": "255.255.255.252", "switchport_mode": "routed", "description": "eBGP transit to core-rtr-02", "enabled": True, "device": devs["core-rtr-01"]},
        {"name": "GigabitEthernet0/2", "ip_address": "198.51.100.17", "netmask": "255.255.255.252", "switchport_mode": "routed", "description": "Downlink to dist-sw-01", "enabled": True, "device": devs["core-rtr-01"]},
        # core-rtr-02
        {"name": "Loopback0", "ip_address": "203.0.113.2", "netmask": "255.255.255.255", "switchport_mode": "routed", "description": "Core-2 BGP Router-ID", "enabled": True, "device": devs["core-rtr-02"]},
        {"name": "GigabitEthernet0/1", "ip_address": "198.51.100.2", "netmask": "255.255.255.252", "switchport_mode": "routed", "description": "eBGP transit to core-rtr-01", "enabled": True, "device": devs["core-rtr-02"]},
        {"name": "GigabitEthernet0/2", "ip_address": "198.51.100.21", "netmask": "255.255.255.252", "switchport_mode": "routed", "description": "Downlink to dist-sw-01", "enabled": True, "device": devs["core-rtr-02"]},
        # dist-sw-01
        {"name": "GigabitEthernet0/1", "ip_address": "198.51.100.18", "netmask": "255.255.255.252", "switchport_mode": "routed", "description": "L3 uplink to core-rtr-01", "enabled": True, "device": devs["dist-sw-01"]},
        {"name": "GigabitEthernet0/2", "ip_address": "198.51.100.22", "netmask": "255.255.255.252", "switchport_mode": "routed", "description": "L3 uplink to core-rtr-02", "enabled": True, "device": devs["dist-sw-01"]},
        {"name": "GigabitEthernet0/3", "switchport_mode": "trunk", "description": "802.1Q trunk to access-sw-01", "enabled": True, "device": devs["dist-sw-01"]},
        # access-sw-01
        {"name": "GigabitEthernet0/1", "switchport_mode": "trunk", "description": "802.1Q trunk to dist-sw-01", "enabled": True, "device": devs["access-sw-01"]},
        {"name": "GigabitEthernet0/2", "switchport_mode": "access", "access_vlan": 100, "description": "User port VLAN 100 CORP_DATA", "enabled": True, "device": devs["access-sw-01"]},
        {"name": "GigabitEthernet0/3", "switchport_mode": "access", "access_vlan": 200, "description": "Phone port VLAN 200 VOICE_LAB", "enabled": True, "device": devs["access-sw-01"]},
    ]
    for itf in itfs_spec:
        obj = client.create(kind="CiscoInterface", data=itf)
        obj.save()
    print(f"Interfaces created: {len(itfs_spec)}")

    bgp_spec = [
        {
            "name": "core1-to-core2-ebgp",
            "peer_ip": "198.51.100.2",
            "remote_asn": 65200,
            "advertise_network": "203.0.113.1",
            "advertise_mask": "255.255.255.255",
            "description": "eBGP peer core-rtr-02",
            "device": devs["core-rtr-01"],
        },
        {
            "name": "core2-to-core1-ebgp",
            "peer_ip": "198.51.100.1",
            "remote_asn": 65100,
            "advertise_network": "203.0.113.2",
            "advertise_mask": "255.255.255.255",
            "description": "eBGP peer core-rtr-01",
            "device": devs["core-rtr-02"],
        },
    ]
    for b in bgp_spec:
        obj = client.create(kind="CiscoBgpSession", data=b)
        obj.save(allow_upsert=True)
    print(f"BGP sessions ready: {len(bgp_spec)}")


if __name__ == "__main__":
    main()
