#!/usr/bin/env python3
"""Build the 4-node mitmproxy v12.3.2 TLS Inspection & Secret-Exfiltration DLP GNS3 lab."""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-mitmproxy-tls-inspection-secret-dlp-egress-lab"
)
FRR_TEMPLATE = os.environ.get("FRR_TEMPLATE_NAME", "FRR - LabForge")
BIRD_TEMPLATE = os.environ.get("BIRD_TEMPLATE_NAME", "BIRD - LabForge")

NODES = [
    ("Corp-Workstation", FRR_TEMPLATE, -360, 0),
    ("Edge-Firewall", FRR_TEMPLATE, 0, 0),
    ("Mitmproxy-TLS-Gateway", BIRD_TEMPLATE, 0, -220),
    ("External-SaaS-API", FRR_TEMPLATE, 360, 0),
]

LINKS = [
    ("Corp-Workstation", 0, "Edge-Firewall", 0),
    ("Mitmproxy-TLS-Gateway", 0, "Edge-Firewall", 1),
    ("External-SaaS-API", 0, "Edge-Firewall", 2),
]


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def main():
    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    for tname in (FRR_TEMPLATE, BIRD_TEMPLATE):
        if tname not in templates:
            sys.exit(f"ERROR: GNS3 template '{tname}' not found on {GNS3_SERVER}")

    projects = api("GET", "/v2/projects")
    existing = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if existing:
        pid = existing["project_id"]
        if existing.get("status") != "opened":
            api("POST", f"/v2/projects/{pid}/open")
        print(f"Reusing existing project {PROJECT_NAME} ({pid})")
    else:
        proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"Created project {PROJECT_NAME} ({pid})")

    current_nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    for name, tname, x, y in NODES:
        if name not in current_nodes:
            node = api(
                "POST",
                f"/v2/projects/{pid}/templates/{templates[tname]}",
                {"name": name, "x": x, "y": y},
            )
            if tname == BIRD_TEMPLATE:
                iface_cfg = (
                    "auto eth0\n"
                    "iface eth0 inet static\n"
                    "\taddress 10.167.20.10\n"
                    "\tnetmask 255.255.255.0\n"
                    "\tgateway 10.167.20.1\n"
                ).encode()
                req = urllib.request.Request(
                    f"{GNS3_SERVER}/v2/projects/{pid}/nodes/{node['node_id']}/files/etc/network/interfaces",
                    data=iface_cfg,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=30) as r:
                    r.read()
            current_nodes[name] = node
            print(f"  + Added {name} ({tname})")

    existing_pairs = {
        tuple(sorted((ep["node_id"], ep["adapter_number"]) for ep in lnk["nodes"]))
        for lnk in api("GET", f"/v2/projects/{pid}/links")
    }
    for a_name, a_adp, b_name, b_adp in LINKS:
        a_id, b_id = current_nodes[a_name]["node_id"], current_nodes[b_name]["node_id"]
        pair = tuple(sorted(((a_id, a_adp), (b_id, b_adp))))
        if pair not in existing_pairs:
            api(
                "POST",
                f"/v2/projects/{pid}/links",
                {
                    "nodes": [
                        {"node_id": a_id, "adapter_number": a_adp, "port_number": 0},
                        {"node_id": b_id, "adapter_number": b_adp, "port_number": 0},
                    ]
                },
            )
            print(f"  + Wired {a_name}:eth{a_adp} <-> {b_name}:eth{b_adp}")

    api("POST", f"/v2/projects/{pid}/nodes/start")
    print("All 4 nodes started successfully.")


if __name__ == "__main__":
    main()
