#!/usr/bin/env python3
"""
Builds the PyInfra Multi-Router 3-AS eBGP Automation & Drift Remediation GNS3 lab.

Topology:
  OOB Automation Plane (10.140.99.0/24 via Mgmt-SW):
    PyInfra-Ctrl (10.140.99.10) <-> Mgmt-SW <-> AS65401-Edge (.99.11), AS65402-Core (.99.12), AS65403-Branch (.99.13)
  3-AS eBGP Data Plane:
    AS65401-Edge (AS 65401, Lo0 10.140.1.1, LAN 172.16.141.1/24)
       <-- eth0 10.140.12.0/30 eth0 -->
    AS65402-Core (AS 65402, Lo0 10.140.2.2)
       <-- eth2 10.140.23.0/30 eth0 -->
    AS65403-Branch (AS 65403, Lo0 10.140.3.3, LAN 172.16.143.1/24)
  OOB-NAT <-> OOB-SW <-> (PyInfra-Ctrl eth1, AS65401-Edge eth3, AS65402-Core eth3, AS65403-Branch eth3) [bootstrap only]

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-pyinfra-multirouter-ebgp-automation")
ROOT = Path(__file__).resolve().parent.parent


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def find_template(templates, *candidates):
    by_name = {t["name"]: t for t in templates}
    for cand in candidates:
        if cand in by_name:
            return by_name[cand]
    for cand in candidates:
        for name, tmpl in by_name.items():
            if cand.lower() in name.lower():
                return tmpl
    raise RuntimeError(f"Could not find any GNS3 template matching: {candidates}")


def main():
    templates = api("GET", "/templates")
    t_frr = find_template(templates, "FRR - LabForge")
    t_sw = find_template(templates, "Ethernet switch")
    t_nat = find_template(templates, "NAT")

    existing = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        print(f"[INFO] Opening existing project {PROJECT_NAME} ({pid})")
        api("POST", f"/projects/{pid}/open")
    else:
        proj = api("POST", "/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"[INFO] Created GNS3 project {PROJECT_NAME} ({pid})")

    def add_node(tmpl, name, x, y):
        existing_nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
        if name in existing_nodes:
            return existing_nodes[name]
        if tmpl.get("builtin") or tmpl.get("template_type") in ("nat", "ethernet_switch"):
            return api("POST", f"/projects/{pid}/nodes", {
                "name": name,
                "node_type": tmpl["template_type"],
                "compute_id": "local",
                "x": x,
                "y": y,
            })
        node = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", {"x": x, "y": y})
        return api("PUT", f"/projects/{pid}/nodes/{node['node_id']}", {"name": name})

    ctrl = add_node(t_frr, "PyInfra-Ctrl", -280, -200)
    mgmt_sw = add_node(t_sw, "Mgmt-SW", 0, -200)
    r1 = add_node(t_frr, "AS65401-Edge", -280, 40)
    r2 = add_node(t_frr, "AS65402-Core", 0, 40)
    r3 = add_node(t_frr, "AS65403-Branch", 280, 40)
    oob_sw = add_node(t_sw, "OOB-SW", 0, -340)
    oob_nat = add_node(t_nat, "OOB-NAT", -280, -340)

    nodes = {n["name"]: n for n in [ctrl, mgmt_sw, r1, r2, r3, oob_sw, oob_nat]}

    links_spec = [
        # OOB SSH Management Plane (10.140.99.0/24)
        ("PyInfra-Ctrl", 0, 0, "Mgmt-SW", 0, 0),
        ("AS65401-Edge", 1, 0, "Mgmt-SW", 0, 1),
        ("AS65402-Core", 1, 0, "Mgmt-SW", 0, 2),
        ("AS65403-Branch", 1, 0, "Mgmt-SW", 0, 3),
        # 3-AS eBGP Data Plane
        ("AS65401-Edge", 0, 0, "AS65402-Core", 0, 0),
        ("AS65402-Core", 2, 0, "AS65403-Branch", 0, 0),
        # Bootstrap-only OOB-NAT fabric (shut down cleanly before verify)
        ("OOB-NAT", 0, 0, "OOB-SW", 0, 0),
        ("PyInfra-Ctrl", 1, 0, "OOB-SW", 0, 1),
        ("AS65401-Edge", 3, 0, "OOB-SW", 0, 2),
        ("AS65402-Core", 3, 0, "OOB-SW", 0, 3),
        ("AS65403-Branch", 3, 0, "OOB-SW", 0, 4),
    ]

    existing_links = api("GET", f"/projects/{pid}/links")
    existing_pairs = {
        tuple(sorted((n["node_id"], n["adapter_number"], n["port_number"]) for n in lk["nodes"]))
        for lk in existing_links
    }
    for a_name, a_ad, a_pt, b_name, b_ad, b_pt in links_spec:
        ep = tuple(sorted([
            (nodes[a_name]["node_id"], a_ad, a_pt),
            (nodes[b_name]["node_id"], b_ad, b_pt),
        ]))
        if ep in existing_pairs:
            continue
        api("POST", f"/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[a_name]["node_id"], "adapter_number": a_ad, "port_number": a_pt},
                {"node_id": nodes[b_name]["node_id"], "adapter_number": b_ad, "port_number": b_pt},
            ]
        })

    print("[INFO] Starting all nodes ...")
    api("POST", f"/projects/{pid}/nodes/start")

    topo = {
        "project_name": PROJECT_NAME,
        "project_id": pid,
        "nodes": [
            {"name": "PyInfra-Ctrl", "template": t_frr["name"], "interfaces": {"eth0": "10.140.99.10/24"}, "role": "PyInfra SSH Controller"},
            {"name": "AS65401-Edge", "template": t_frr["name"], "asn": 65401, "interfaces": {"lo": "10.140.1.1/32", "eth0": "10.140.12.1/30", "eth1": "10.140.99.11/24", "eth2": "172.16.141.1/24"}},
            {"name": "AS65402-Core", "template": t_frr["name"], "asn": 65402, "interfaces": {"lo": "10.140.2.2/32", "eth0": "10.140.12.2/30", "eth1": "10.140.99.12/24", "eth2": "10.140.23.1/30"}},
            {"name": "AS65403-Branch", "template": t_frr["name"], "asn": 65403, "interfaces": {"lo": "10.140.3.3/32", "eth0": "10.140.23.2/30", "eth1": "10.140.99.13/24", "eth2": "172.16.143.1/24"}},
        ],
        "links": [
            {"a": "PyInfra-Ctrl:eth0", "b": "Mgmt-SW", "subnet": "10.140.99.0/24"},
            {"a": "AS65401-Edge:eth0", "b": "AS65402-Core:eth0", "subnet": "10.140.12.0/30"},
            {"a": "AS65402-Core:eth2", "b": "AS65403-Branch:eth0", "subnet": "10.140.23.0/30"},
        ],
    }
    gns3_dir = ROOT / "gns3"
    gns3_dir.mkdir(parents=True, exist_ok=True)
    (gns3_dir / "topology.json").write_text(json.dumps(topo, indent=2) + "\n")
    print(f"[OK] Lab created & started. Topology saved to {gns3_dir / 'topology.json'}")


if __name__ == "__main__":
    main()
