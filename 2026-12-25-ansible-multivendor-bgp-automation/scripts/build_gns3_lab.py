#!/usr/bin/env python3
"""
Builds the GNS3 topology for Demo #10:
Ansible Multi-Vendor 3-AS eBGP Automation & Idempotent Drift Remediation Lab
(Arista cEOS AS 65100 <-> FRR WAN-FRR1 AS 65200 <-> FRR Branch-FRR2 AS 65300 over OOB SSH).

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-ansible-multivendor-bgp-automation")


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def find_template(templates, name: str):
    for t in templates:
        if t["name"] == name:
            return t
    raise RuntimeError(f"Required GNS3 template not found: {name}")


def main():
    for p in api("GET", "/projects"):
        if p["name"] == PROJECT_NAME:
            print(f"[INFO] Project {PROJECT_NAME} already exists ({p['project_id']})")
            return p["project_id"]

    templates = api("GET", "/templates")
    t_frr = find_template(templates, "FRR - LabForge")
    t_ceos = find_template(templates, "Arista cEOS-lab - LabForge")
    t_sw = find_template(templates, "Ethernet switch")
    t_nat = find_template(templates, "NAT")

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"[OK] Created GNS3 project {PROJECT_NAME} ({pid})")

    def add_node(tmpl, name, x, y):
        node = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", {"x": x, "y": y, "compute_id": "local"})
        api("PUT", f"/projects/{pid}/nodes/{node['node_id']}", {"name": name})
        node["name"] = name
        print(f"  [+] Added node {name:14s} ({tmpl['name']}) -> {node['node_id']}")
        return node

    ctrl = add_node(t_frr, "Ansible-Ctrl", -500, 0)
    sw = add_node(t_sw, "Mgmt-SW", -280, 0)
    ceos = add_node(t_ceos, "DC-CEOS1", 20, -140)
    wan = add_node(t_frr, "WAN-FRR1", 260, 0)
    br = add_node(t_frr, "Branch-FRR2", 500, 0)
    oob = add_node(t_nat, "OOB-NAT", -500, 200)

    def link(na, aa, pa, nb, ab, pb, label=""):
        api(
            "POST",
            f"/projects/{pid}/links",
            {
                "nodes": [
                    {"node_id": na["node_id"], "adapter_number": aa, "port_number": pa},
                    {"node_id": nb["node_id"], "adapter_number": ab, "port_number": pb},
                ]
            },
        )
        print(f"  [~] Linked {na['name']}[{aa}/{pa}] <-> {nb['name']}[{ab}/{pb}] {label}")

    # OOB SSH Management Plane (10.97.0.0/24)
    link(ctrl, 0, 0, sw, 0, 0, "(OOB 10.97.0.10)")
    link(ceos, 0, 0, sw, 0, 1, "(OOB 10.97.0.11)")
    link(wan, 0, 0, sw, 0, 2, "(OOB 10.97.0.21)")
    link(br, 0, 0, sw, 0, 3, "(OOB 10.97.0.22)")
    link(ctrl, 1, 0, oob, 0, 0, "(OOB-NAT package install)")

    # 3-AS eBGP Data Plane
    link(ceos, 1, 0, wan, 1, 0, "(10.100.12.0/30: AS 65100 <-> AS 65200)")
    link(wan, 2, 0, br, 1, 0, "(10.100.23.0/30: AS 65200 <-> AS 65300)")

    print(f"[DONE] Topology built for {PROJECT_NAME} ({pid})")
    return pid


if __name__ == "__main__":
    main()
