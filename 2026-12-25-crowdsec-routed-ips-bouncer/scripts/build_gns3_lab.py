#!/usr/bin/env python3
"""
Builds the GNS3 topology for Demo #8:
CrowdSec Routed IPS & Automated nftables Bouncer SecOps Lab
(Cisco IOSv 15.9 Edge Router + FRR OSPF + Nginx Reverse Proxy + CrowdSec v1.8.3 + nftables Bouncer).

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-crowdsec-routed-ips-bouncer")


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
    projects = api("GET", "/projects")
    for p in projects:
        if p["name"] == PROJECT_NAME:
            print(f"[INFO] Project {PROJECT_NAME} already exists ({p['project_id']})")
            return p["project_id"]

    templates = api("GET", "/templates")
    t_frr = find_template(templates, "FRR - LabForge")
    t_iosv = find_template(templates, "Cisco IOSv 15.9.3-M12 (CML)")
    t_sw = find_template(templates, "Ethernet switch")
    t_nat = find_template(templates, "NAT")

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"[OK] Created GNS3 project {PROJECT_NAME} ({pid})")

    def add_node(tmpl, name, x, y, extra=None):
        payload = {"x": x, "y": y, "compute_id": "local"}
        if extra:
            payload.update(extra)
        node = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", payload)
        api("PUT", f"/projects/{pid}/nodes/{node['node_id']}", {"name": name})
        node["name"] = name
        print(f"  [+] Added node {name:16s} ({tmpl['name']}) -> {node['node_id']}")
        return node

    attacker = add_node(t_frr, "Attacker-Host", -520, -140)
    legit = add_node(t_frr, "Legit-Client", -520, 120)
    wan_sw = add_node(t_sw, "WAN-SW", -290, -10)
    edge_ios = add_node(t_iosv, "Edge-IOSv", -50, -10)
    cs_gw = add_node(t_frr, "CrowdSec-GW", 220, -10)
    dmz_app = add_node(t_frr, "DMZ-WebApp", 480, -10)
    oob_nat = add_node(t_nat, "OOB-NAT", 220, 200)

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

    # WAN segment (198.51.100.0/24)
    link(attacker, 0, 0, wan_sw, 0, 0, "(WAN 198.51.100.10)")
    link(legit, 0, 0, wan_sw, 0, 1, "(WAN 198.51.100.20)")
    link(edge_ios, 0, 0, wan_sw, 0, 2, "(Gi0/0 198.51.100.1)")
    # OSPF Area 0 transit (10.255.80.0/30)
    link(edge_ios, 1, 0, cs_gw, 0, 0, "(Gi0/1 .80.1 <-> eth0 .80.2)")
    # Protected DMZ segment (172.16.80.0/24)
    link(cs_gw, 1, 0, dmz_app, 0, 0, "(DMZ eth1 .80.1 <-> eth0 .80.10)")
    # Isolated OOB-NAT on CrowdSec-GW eth2 for binary/package install
    link(cs_gw, 2, 0, oob_nat, 0, 0, "(OOB-NAT on eth2)")

    print(f"[DONE] Topology built for project {PROJECT_NAME} ({pid})")
    return pid


if __name__ == "__main__":
    main()
