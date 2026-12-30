#!/usr/bin/env python3
"""
Creates the 4-node LLDAP Zero-Trust Segmented LDAPv3 RBAC Lab in GNS3 via REST API.
Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-lldap-segmented-ldap-rbac-netops-auth-lab"


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read()
        return json.loads(body) if body else {}


def main():
    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    frr_tid = templates.get("FRR - LabForge")
    if not frr_tid:
        raise SystemExit("Required GNS3 template 'FRR - LabForge' not found.")

    existing = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        api("POST", f"/v2/projects/{pid}/open")
        print(f"Opened existing project {PROJECT_NAME} ({pid})")
    else:
        proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"Created project {PROJECT_NAME} ({pid})")

    nodes_map = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    specs = [
        ("NetOps-Client", -340, 0),
        ("Edge-Firewall-FRR", 0, 0),
        ("Core-NetOps-Gateway", 0, -200),
        ("LLDAP-Server", 340, 0),
    ]
    for name, x, y in specs:
        if name not in nodes_map:
            n = api("POST", f"/v2/projects/{pid}/templates/{frr_tid}", {"x": x, "y": y, "name": name})
            nodes_map[name] = n
            print(f"  + Added node {name} ({n['node_id']})")

    existing_links = api("GET", f"/v2/projects/{pid}/links")
    if not existing_links:
        link_defs = [
            ("NetOps-Client", 0, "Edge-Firewall-FRR", 0),
            ("Core-NetOps-Gateway", 0, "Edge-Firewall-FRR", 1),
            ("LLDAP-Server", 0, "Edge-Firewall-FRR", 2),
        ]
        for a, pa, b, pb in link_defs:
            api("POST", f"/v2/projects/{pid}/links", {
                "nodes": [
                    {"node_id": nodes_map[a]["node_id"], "adapter_number": pa, "port_number": 0},
                    {"node_id": nodes_map[b]["node_id"], "adapter_number": pb, "port_number": 0},
                ]
            })
            print(f"  + Linked {a}:eth{pa} <-> {b}:eth{pb}")

    api("POST", f"/v2/projects/{pid}/nodes/start")
    print(f"Started all 4 nodes in {PROJECT_NAME} ({pid}).")


if __name__ == "__main__":
    main()
