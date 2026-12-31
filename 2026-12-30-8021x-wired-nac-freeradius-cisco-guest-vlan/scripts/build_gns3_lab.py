#!/usr/bin/env python3
"""
Recreate the 802.1X Wired NAC (Cisco IOSvL2 2020 + Cisco IOSv + FreeRADIUS 3) GNS3 lab from scratch.
Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
API = f"{GNS3_SERVER}/v2"
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-8021x-wired-nac-freeradius-cisco-guest-vlan")


def api(method: str, path: str, payload=None):
    req = urllib.request.Request(
        API + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read().decode()
        return json.loads(body) if body.strip() else {}


def find_template(templates: list[dict], keywords: list[str]) -> str:
    for kw in keywords:
        for t in templates:
            if kw.lower() in t.get("name", "").lower():
                return t["template_id"]
    raise RuntimeError(f"Could not find a GNS3 template matching any of: {keywords}")


def main():
    templates = api("GET", "/templates")
    t_iosvl2 = find_template(templates, ["Cisco IOSvL2 2020", "IOSvL2"])
    t_iosv = find_template(templates, ["Cisco IOSv 15.9", "Cisco IOSv"])
    t_linux = find_template(templates, ["FRR - LabForge", "Alpine", "Ubuntu"])

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created GNS3 project '{PROJECT_NAME}' ({pid})")

    sw = api("POST", f"/projects/{pid}/templates/{t_iosvl2}", {"name": "Cisco-Access-SW", "x": 0, "y": 0})
    gw = api("POST", f"/projects/{pid}/templates/{t_iosv}", {"name": "Cisco-Core-GW", "x": 0, "y": -200})
    rad = api("POST", f"/projects/{pid}/templates/{t_linux}", {"name": "FreeRADIUS-Auth", "x": 260, "y": -100})
    corp = api("POST", f"/projects/{pid}/templates/{t_linux}", {"name": "Corp-Laptop", "x": -220, "y": 180})
    guest = api("POST", f"/projects/{pid}/templates/{t_linux}", {"name": "Unknown-Guest-PC", "x": 220, "y": 180})

    nat1 = api("POST", f"/projects/{pid}/nodes", {"name": "OOB-NAT-RAD", "node_type": "nat", "compute_id": "local", "x": 450, "y": -100})
    nat2 = api("POST", f"/projects/{pid}/nodes", {"name": "OOB-NAT-CORP", "node_type": "nat", "compute_id": "local", "x": -450, "y": 180})
    nat3 = api("POST", f"/projects/{pid}/nodes", {"name": "OOB-NAT-GUEST", "node_type": "nat", "compute_id": "local", "x": 450, "y": 180})

    def link(n1, a1, p1, n2, a2, p2):
        api("POST", f"/projects/{pid}/links", {
            "nodes": [
                {"node_id": n1["node_id"], "adapter_number": a1, "port_number": p1},
                {"node_id": n2["node_id"], "adapter_number": a2, "port_number": p2},
            ]
        })

    link(sw, 0, 0, gw, 0, 0)      # Trunk VLAN 10,20,50,99
    link(sw, 1, 0, corp, 0, 0)    # Access Gi0/1 -> Corp-Laptop (Dynamic VLAN 10)
    link(sw, 2, 0, guest, 0, 0)   # Access Gi0/2 -> Unknown-Guest-PC (Auth-Fail VLAN 99)
    link(sw, 3, 0, rad, 0, 0)     # Access Gi0/3 -> FreeRADIUS-Auth (VLAN 20)
    link(rad, 1, 0, nat1, 0, 0)
    link(corp, 1, 0, nat2, 0, 0)
    link(guest, 1, 0, nat3, 0, 0)

    print("Topology wired cleanly! Start all nodes in GNS3 and apply configs from configs/ per README.md.")


if __name__ == "__main__":
    main()
