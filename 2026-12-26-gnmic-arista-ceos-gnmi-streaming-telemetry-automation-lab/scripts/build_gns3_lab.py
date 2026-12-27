#!/usr/bin/env python3
"""Build the 7-node openconfig/gnmic v0.50.0 + Real Arista cEOS 4.37.0F gNMI Automation Lab in GNS3."""
import json
import os
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-gnmic-arista-ceos-gnmi-streaming-telemetry-automation-lab"
)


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
    for req_t in ("FRR - LabForge", "Arista cEOS-lab - LabForge"):
        if req_t not in templates:
            sys.exit(f"ERROR: Required GNS3 template '{req_t}' not found on {GNS3_SERVER}")

    for p in api("GET", "/v2/projects"):
        if p["name"] == PROJECT_NAME:
            print(f"Deleting existing {PROJECT_NAME} ({p['project_id']})...")
            api("POST", f"/v2/projects/{p['project_id']}/nodes/stop")
            api("DELETE", f"/v2/projects/{p['project_id']}")

    proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created project {PROJECT_NAME} ({pid})")

    layout = [
        ("gNMIc-Automation-Hub", "FRR - LabForge", -420, -140),
        ("Prometheus-TSDB", "FRR - LabForge", -420, 140),
        ("Mgmt-Switch", "Ethernet switch", -220, 0),
        ("Mgmt-Firewall-FRR", "FRR - LabForge", -20, 0),
        ("cEOS-Mgmt-Switch", "Ethernet switch", 160, 0),
        ("cEOS-Leaf1", "Arista cEOS-lab - LabForge", 380, -140),
        ("cEOS-Leaf2", "Arista cEOS-lab - LabForge", 380, 140),
    ]
    nodes = {}
    for name, tmpl, x, y in layout:
        if tmpl == "Ethernet switch":
            n = api("POST", f"/v2/projects/{pid}/nodes", {
                "name": name, "node_type": "ethernet_switch", "compute_id": "local", "x": x, "y": y
            })
        else:
            n = api("POST", f"/v2/projects/{pid}/templates/{templates[tmpl]}", {"x": x, "y": y})
            api("PUT", f"/v2/projects/{pid}/nodes/{n['node_id']}", {"name": name})
        nodes[name] = n["node_id"]
        print(f"  + Added {name} ({tmpl})")

    links = [
        ("gNMIc-Automation-Hub", 0, 0, "Mgmt-Switch", 0, 0),
        ("Prometheus-TSDB", 0, 0, "Mgmt-Switch", 0, 1),
        ("Mgmt-Switch", 0, 2, "Mgmt-Firewall-FRR", 0, 0),
        ("Mgmt-Firewall-FRR", 1, 0, "cEOS-Mgmt-Switch", 0, 0),
        ("cEOS-Leaf1", 1, 0, "cEOS-Mgmt-Switch", 0, 1),  # adapter 1 = eth1 = Ethernet1 (OOB Mgmt)
        ("cEOS-Leaf2", 1, 0, "cEOS-Mgmt-Switch", 0, 2),  # adapter 1 = eth1 = Ethernet1 (OOB Mgmt)
        ("cEOS-Leaf1", 2, 0, "cEOS-Leaf2", 2, 0),        # adapter 2 = eth2 = Ethernet2 (Fabric)
    ]
    for a, aa, ap, b, ba, bp in links:
        api("POST", f"/v2/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[a], "adapter_number": aa, "port_number": ap},
                {"node_id": nodes[b], "adapter_number": ba, "port_number": bp},
            ]
        })
        print(f"  + Wired {a} <-> {b}")

    api("POST", f"/v2/projects/{pid}/nodes/start")
    for _ in range(40):
        cur = api("GET", f"/v2/projects/{pid}/nodes")
        if all(n["status"] == "started" for n in cur):
            print("All 7 nodes started successfully.")
            return
        time.sleep(0.5)
    sys.exit("ERROR: Timed out waiting for nodes to start.")


if __name__ == "__main__":
    main()
