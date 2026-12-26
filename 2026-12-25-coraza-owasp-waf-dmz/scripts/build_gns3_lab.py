#!/usr/bin/env python3
"""
Builds the GNS3 topology for Demo #9:
OWASP Coraza Layer 7 WAF & Core Rule Set (CRS v4) Routed DMZ Protection Lab
(WAN-Client -> Edge-BGP AS 65090 <-> WAF-GW AS 65091 [Caddy + Coraza WAF + nftables] -> App-Backend).

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-coraza-owasp-waf-dmz")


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

    wan = add_node(t_frr, "WAN-Client", -440, 0)
    edge = add_node(t_frr, "Edge-BGP", -180, 0)
    waf = add_node(t_frr, "WAF-GW", 100, 0)
    app = add_node(t_frr, "App-Backend", 380, 0)
    oob = add_node(t_nat, "OOB-NAT", 100, 210)

    def link(na, aa, nb, ab, label=""):
        api(
            "POST",
            f"/projects/{pid}/links",
            {
                "nodes": [
                    {"node_id": na["node_id"], "adapter_number": aa, "port_number": 0},
                    {"node_id": nb["node_id"], "adapter_number": ab, "port_number": 0},
                ]
            },
        )
        print(f"  [~] Linked {na['name']}[eth{aa}] <-> {nb['name']}[eth{ab}] {label}")

    link(wan, 0, edge, 0, "(WAN 203.0.113.0/24)")
    link(edge, 1, waf, 0, "(eBGP 10.255.90.0/30: AS 65090 <-> AS 65091)")
    link(waf, 1, app, 0, "(Protected DMZ 172.16.90.0/24)")
    link(waf, 2, oob, 0, "(Isolated OOB-NAT setup only)")

    print(f"[DONE] Topology built for {PROJECT_NAME} ({pid})")
    return pid


if __name__ == "__main__":
    main()
