#!/usr/bin/env python3
"""Recreate the 5-node BIND9 DNSSEC + RPZ + MikroTik CHR 7.25.1 GNS3 lab via GNS3 REST API."""
import json
import os
import urllib.request

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3}/v2{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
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


def build_lab(project_name: str = "ag-demo-bind9-dnssec-rpz"):
    templates = api("GET", "/templates")
    t_mt = find_template(templates, "MikroTik CHR 7.25.1", "MikroTik CHR")
    t_bind = find_template(templates, "AG-BIND9-DNSSEC-Node")

    for p in api("GET", "/projects"):
        if p["name"] == project_name:
            api("POST", f"/projects/{p['project_id']}/close")
            api("DELETE", f"/projects/{p['project_id']}")

    proj = api("POST", "/projects", {"name": project_name})
    pid = proj["project_id"]

    nodes = {}
    layout = [
        ("Workstation-Client", t_bind["template_id"], -420, 0),
        ("MikroTik-Edge-GW", t_mt["template_id"], -80, 0),
        ("BIND9-Validating-Resolver", t_bind["template_id"], -80, -240),
        ("Auth-DNS-Good-Signed", t_bind["template_id"], 420, -140),
        ("Auth-DNS-Tampered", t_bind["template_id"], 420, 140),
    ]
    for name, tid, x, y in layout:
        nd = api("POST", f"/projects/{pid}/templates/{tid}", {"x": x, "y": y})
        api("PUT", f"/projects/{pid}/nodes/{nd['node_id']}", {"name": name})
        nodes[name] = nd["node_id"]

    sw = api("POST", f"/projects/{pid}/nodes", {
        "name": "Ext-DNS-Switch",
        "node_type": "ethernet_switch",
        "compute_id": "local",
        "x": 180,
        "y": 0,
    })
    nodes["Ext-DNS-Switch"] = sw["node_id"]

    def link(n1, a1, p1, n2, a2, p2):
        api("POST", f"/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[n1], "adapter_number": a1, "port_number": p1},
                {"node_id": nodes[n2], "adapter_number": a2, "port_number": p2},
            ]
        })

    # ether1=adapter0, ether2=adapter1, ether3=adapter2 on MikroTik CHR
    link("Workstation-Client", 0, 0, "MikroTik-Edge-GW", 0, 0)
    link("BIND9-Validating-Resolver", 0, 0, "MikroTik-Edge-GW", 1, 0)
    link("MikroTik-Edge-GW", 2, 0, "Ext-DNS-Switch", 0, 0)
    link("Auth-DNS-Good-Signed", 0, 0, "Ext-DNS-Switch", 0, 1)
    link("Auth-DNS-Tampered", 0, 0, "Ext-DNS-Switch", 0, 2)

    print(f"Created GNS3 project {project_name} ({pid}) with {len(nodes)} nodes.")
    return pid, nodes


if __name__ == "__main__":
    build_lab()
