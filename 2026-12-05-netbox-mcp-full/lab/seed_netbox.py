"""Seed the isolated NetBox 4.7 lab with synthetic RFC 5737 network inventory."""
import os
import sys
import time
import json
import httpx

NETBOX_URL = os.environ.get("NETBOX_URL", "http://127.0.0.1:18080").rstrip("/")
ADMIN_TOKEN = os.environ.get("SUPERUSER_API_TOKEN", "<NETBOX_ADMIN_TOKEN>")
HEADERS = {
    "Authorization": f"Token {ADMIN_TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}


def wait_ready(client: httpx.Client, timeout: int = 360) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = client.get(f"{NETBOX_URL}/api/status/", headers=HEADERS, timeout=5)
            if r.status_code == 200:
                print("NetBox ready:", r.json().get("netbox-version"))
                return
        except Exception:
            pass
        time.sleep(3)
    raise RuntimeError("NetBox did not become ready in time")


def get_or_create(client: httpx.Client, path: str, lookup: dict, payload: dict) -> dict:
    r = client.get(f"{NETBOX_URL}/api/{path}/", params=lookup, headers=HEADERS)
    r.raise_for_status()
    results = r.json().get("results", [])
    if results:
        return results[0]
    r = client.post(f"{NETBOX_URL}/api/{path}/", json=payload, headers=HEADERS)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"POST {path} failed ({r.status_code}): {r.text}")
    return r.json()


def main() -> None:
    with httpx.Client(timeout=20) as client:
        wait_ready(client)

        sites = {}
        for slug, name, facility, desc in [
            ("dc-east-01", "Ashburn DC East", "EQX-DC14-LAB", "Primary East Coast data center (synthetic lab)"),
            ("dc-west-01", "San Jose DC West", "SV5-LAB", "Secondary West Coast data center (synthetic lab)"),
            ("branch-chi-01", "Chicago Branch", "CHI-BR-01", "Midwest branch office (synthetic lab)"),
        ]:
            sites[slug] = get_or_create(
                client,
                "dcim/sites",
                {"slug": slug},
                {"name": name, "slug": slug, "status": "active", "facility": facility, "description": desc},
            )

        roles = {}
        for slug, name, color in [
            ("core-router", "Core Router", "2196f3"),
            ("dist-switch", "Distribution Switch", "4caf50"),
            ("edge-firewall", "Edge Firewall", "f44336"),
            ("access-switch", "Access Switch", "ff9800"),
        ]:
            roles[slug] = get_or_create(
                client,
                "dcim/device-roles",
                {"slug": slug},
                {"name": name, "slug": slug, "color": color},
            )

        mfgs = {}
        for slug, name in [
            ("cisco", "Cisco"),
            ("arista", "Arista"),
            ("palo-alto-networks", "Palo Alto Networks"),
        ]:
            mfgs[slug] = get_or_create(
                client,
                "dcim/manufacturers",
                {"slug": slug},
                {"name": name, "slug": slug},
            )

        dtypes = {}
        for slug, model, mfg_slug in [
            ("c8500-12x", "Catalyst 8500-12X", "cisco"),
            ("dcs-7280r3", "7280R3-48YC8", "arista"),
            ("pa-3420", "PA-3420", "palo-alto-networks"),
        ]:
            dtypes[slug] = get_or_create(
                client,
                "dcim/device-types",
                {"slug": slug},
                {"manufacturer": mfgs[mfg_slug]["id"], "model": model, "slug": slug},
            )

        vrfs = {}
        for name, rd, desc in [
            ("CORP-VRF", "65001:100", "Corporate routing table"),
            ("DMZ-VRF", "65001:200", "Edge DMZ routing table"),
        ]:
            vrfs[name] = get_or_create(
                client,
                "ipam/vrfs",
                {"name": name},
                {"name": name, "rd": rd, "description": desc},
            )

        prefix_specs = [
            ("192.0.2.0/24", "container", "dc-east-01", "CORP-VRF", "Ashburn DC East aggregate"),
            ("192.0.2.0/26", "active", "dc-east-01", "CORP-VRF", "Ashburn Core & Distribution Management"),
            ("192.0.2.64/26", "active", "dc-east-01", "DMZ-VRF", "Ashburn Edge Firewall DMZ"),
            ("198.51.100.0/24", "container", "dc-west-01", "CORP-VRF", "San Jose DC West aggregate"),
            ("198.51.100.0/26", "active", "dc-west-01", "CORP-VRF", "San Jose Core Management"),
            ("198.51.100.64/26", "active", "dc-west-01", "DMZ-VRF", "San Jose Edge Firewall DMZ"),
            ("203.0.113.0/24", "container", "branch-chi-01", "CORP-VRF", "Chicago Branch aggregate"),
            ("203.0.113.0/26", "active", "branch-chi-01", "CORP-VRF", "Chicago Branch LAN & WAN"),
        ]
        for cidr, status, site_slug, vrf_name, desc in prefix_specs:
            get_or_create(
                client,
                "ipam/prefixes",
                {"prefix": cidr},
                {
                    "prefix": cidr,
                    "status": status,
                    "vrf": vrfs[vrf_name]["id"],
                    "description": desc,
                },
            )

        device_specs = [
            ("core-rtr-01.lab.internal", "dc-east-01", "core-router", "c8500-12x", "active", "192.0.2.1/26", "CORP-VRF", "Primary BGP edge router Ashburn"),
            ("core-rtr-02.lab.internal", "dc-east-01", "core-router", "c8500-12x", "active", "192.0.2.2/26", "CORP-VRF", "Secondary BGP edge router Ashburn"),
            ("fw-edge-01.lab.internal", "dc-east-01", "edge-firewall", "pa-3420", "active", "192.0.2.65/26", "DMZ-VRF", "Perimeter firewall Ashburn"),
            ("dist-sw-01.lab.internal", "dc-east-01", "dist-switch", "dcs-7280r3", "active", "192.0.2.3/26", "CORP-VRF", "Spine distribution switch Ashburn"),
            ("core-rtr-03.lab.internal", "dc-west-01", "core-router", "c8500-12x", "active", "198.51.100.1/26", "CORP-VRF", "Primary BGP edge router San Jose"),
            ("fw-edge-02.lab.internal", "dc-west-01", "edge-firewall", "pa-3420", "staged", "198.51.100.65/26", "DMZ-VRF", "Perimeter firewall San Jose (staged)"),
            ("br-rtr-01.lab.internal", "branch-chi-01", "core-router", "c8500-12x", "active", "203.0.113.1/26", "CORP-VRF", "Branch WAN router Chicago"),
            ("br-sw-01.lab.internal", "branch-chi-01", "access-switch", "dcs-7280r3", "offline", "203.0.113.2/26", "CORP-VRF", "Branch access switch Chicago (RMA)"),
        ]

        devices = {}
        for name, site_slug, role_slug, dtype_slug, status, ip_cidr, vrf_name, desc in device_specs:
            dev = get_or_create(
                client,
                "dcim/devices",
                {"name": name},
                {
                    "name": name,
                    "site": sites[site_slug]["id"],
                    "role": roles[role_slug]["id"],
                    "device_type": dtypes[dtype_slug]["id"],
                    "status": status,
                    "description": desc,
                },
            )
            devices[name] = dev
            iface = get_or_create(
                client,
                "dcim/interfaces",
                {"device_id": dev["id"], "name": "Mgmt0"},
                {"device": dev["id"], "name": "Mgmt0", "type": "1000base-t", "enabled": True},
            )
            ip_obj = get_or_create(
                client,
                "ipam/ip-addresses",
                {"address": ip_cidr},
                {
                    "address": ip_cidr,
                    "status": "active",
                    "vrf": vrfs[vrf_name]["id"],
                    "dns_name": name,
                    "assigned_object_type": "dcim.interface",
                    "assigned_object_id": iface["id"],
                    "description": f"Management IP for {name}",
                },
            )
            if not dev.get("primary_ip4"):
                r = client.patch(
                    f"{NETBOX_URL}/api/dcim/devices/{dev['id']}/",
                    json={"primary_ip4": ip_obj["id"]},
                    headers=HEADERS,
                )
                r.raise_for_status()

        # Perform two realistic documented updates so changelogs have clear audit entries
        r1 = client.patch(
            f"{NETBOX_URL}/api/dcim/devices/{devices['core-rtr-02.lab.internal']['id']}/",
            json={"comments": "CHG-2026-412: Updated BGP route-policy for Ashburn primary uplink"},
            headers=HEADERS,
        )
        r1.raise_for_status()
        r2 = client.patch(
            f"{NETBOX_URL}/api/dcim/devices/{devices['fw-edge-02.lab.internal']['id']}/",
            json={"comments": "CHG-2026-415: Staged for San Jose maintenance cutover window"},
            headers=HEADERS,
        )
        r2.raise_for_status()

        summary = {
            "sites": len(sites),
            "roles": len(roles),
            "manufacturers": len(mfgs),
            "device_types": len(dtypes),
            "vrfs": len(vrfs),
            "prefixes": len(prefix_specs),
            "devices": len(devices),
        }
        print("SEED_SUMMARY:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
