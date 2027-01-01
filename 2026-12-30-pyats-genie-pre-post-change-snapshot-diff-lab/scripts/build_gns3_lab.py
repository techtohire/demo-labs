#!/usr/bin/env python3
"""Recreate the 7-node Cisco pyATS/Genie Multi-Vendor Ring (3x Cisco IOSv + Arista cEOS) via GNS3 REST API."""
import json
import os
import urllib.request

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"}, method=method
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def find_template(templates, *needles):
    for n in needles:
        for t in templates:
            if n.lower() in t["name"].lower():
                return t
    raise RuntimeError(f"Template not found for {needles}")


def build_lab(project_name: str = "ag-demo-pyats-genie-diff"):
    templates = api("GET", "/templates")
    t_iosv = find_template(templates, "Cisco IOSv 15.9.3-M12")
    t_ceos = find_template(templates, "Arista cEOS-lab - LabForge")
    t_pyats = find_template(templates, "AG-pyATS-Runner")
    t_host = find_template(templates, "AG-BIND9-DNSSEC-Node")

    for p in api("GET", "/projects"):
        if p["name"] == project_name:
            api("POST", f"/projects/{p['project_id']}/close")
            api("DELETE", f"/projects/{p['project_id']}")

    proj = api("POST", "/projects", {"name": project_name})
    pid = proj["project_id"]

    nodes = {}
    layout = [
        ("PyATS-Runner", t_pyats["template_id"], 0, -340),
        ("Host-A", t_host["template_id"], -540, 0),
        ("Dist-1", t_iosv["template_id"], -280, 0),
        ("Core-1", t_iosv["template_id"], 0, -130),
        ("Core-2", t_iosv["template_id"], 0, 130),
        ("Edge-1", t_ceos["template_id"], 280, 0),
        ("Host-B", t_host["template_id"], 540, 0),
    ]
    for name, tid, x, y in layout:
        nd = api("POST", f"/projects/{pid}/templates/{tid}", {"x": x, "y": y})
        api("PUT", f"/projects/{pid}/nodes/{nd['node_id']}", {"name": name})
        nodes[name] = nd["node_id"]

    sw = api("POST", f"/projects/{pid}/nodes", {
        "name": "Mgmt-Switch",
        "node_type": "ethernet_switch",
        "compute_id": "local",
        "x": 0,
        "y": -235,
    })
    nodes["Mgmt-Switch"] = sw["node_id"]

    def link(n1, a1, p1, n2, a2, p2):
        api("POST", f"/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[n1], "adapter_number": a1, "port_number": p1},
                {"node_id": nodes[n2], "adapter_number": a2, "port_number": p2},
            ]
        })

    # Management plane (10.205.0.0/24): Gi0/0 on IOSv, Ethernet4 (adapter 4) on Arista cEOS
    link("PyATS-Runner", 0, 0, "Mgmt-Switch", 0, 0)
    link("Dist-1", 0, 0, "Mgmt-Switch", 0, 1)
    link("Core-1", 0, 0, "Mgmt-Switch", 0, 2)
    link("Core-2", 0, 0, "Mgmt-Switch", 0, 3)
    link("Edge-1", 4, 0, "Mgmt-Switch", 0, 4)

    # Data plane redundant OSPF ring
    link("Dist-1", 1, 0, "Core-1", 1, 0)   # Dist-1 Gi0/1 <-> Core-1 Gi0/1 (10.205.11.0/30)
    link("Dist-1", 2, 0, "Core-2", 1, 0)   # Dist-1 Gi0/2 <-> Core-2 Gi0/1 (10.205.12.0/30)
    link("Core-1", 2, 0, "Edge-1", 1, 0)   # Core-1 Gi0/2 <-> Edge-1 Ethernet1 (10.205.21.0/30)
    link("Core-2", 2, 0, "Edge-1", 2, 0)   # Core-2 Gi0/2 <-> Edge-1 Ethernet2 (10.205.22.0/30)
    link("Dist-1", 3, 0, "Host-A", 0, 0)   # Dist-1 Gi0/3 <-> Host-A eth0 (10.205.10.0/24)
    link("Edge-1", 3, 0, "Host-B", 0, 0)   # Edge-1 Ethernet3 <-> Host-B eth0 (10.205.20.0/24)

    print(f"Created GNS3 project {project_name} ({pid}) with {len(nodes)} nodes.")
    return pid, nodes


if __name__ == "__main__":
    build_lab()
