#!/usr/bin/env python3
"""
Builds the GNS3 topology for Demo #11:
ProjectDiscovery Nuclei YAML Vulnerability Scanning & Patch Verification Across a Routed OSPF Network.

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-nuclei-routed-vuln-scanner")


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
    t_sw = find_template(templates, "Ethernet switch")
    t_nat = find_template(templates, "NAT")

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"[OK] Created GNS3 project {PROJECT_NAME} ({pid})")

    def add_node(tmpl, name, x, y):
        node = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", {"x": x, "y": y, "compute_id": "local"})
        api("PUT", f"/projects/{pid}/nodes/{node['node_id']}", {"name": name})
        node["name"] = name
        print(f"  [+] Added node {name:16s} ({tmpl['name']}) -> {node['node_id']}")
        return node

    scanner = add_node(t_frr, "Nuclei-Scanner", -480, 0)
    r1 = add_node(t_frr, "Core-OSPF1", -210, 0)
    r2 = add_node(t_frr, "App-OSPF2", 60, 0)
    sw = add_node(t_sw, "App-SW", 280, 0)
    w_vuln = add_node(t_frr, "Web-Vuln", 510, -130)
    w_hard = add_node(t_frr, "Web-Hardened", 510, 130)
    oob = add_node(t_nat, "OOB-NAT", -480, 210)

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

    link(scanner, 0, 0, r1, 0, 0, "(SecOps 10.110.10.0/24)")
    link(scanner, 1, 0, oob, 0, 0, "(OOB-NAT download only)")
    link(r1, 1, 0, r2, 0, 0, "(OSPF Area 0 10.255.110.0/30)")
    link(r2, 1, 0, sw, 0, 0, "(App-DMZ 10.110.20.1/24)")
    link(w_vuln, 0, 0, sw, 0, 1, "(Web-Vuln 10.110.20.10)")
    link(w_hard, 0, 0, sw, 0, 2, "(Web-Hardened 10.110.20.20)")

    print(f"[DONE] Topology built for {PROJECT_NAME} ({pid})")
    return pid


if __name__ == "__main__":
    main()
