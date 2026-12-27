#!/usr/bin/env python3
"""
Builds the Prometheus v3.17.0 + Blackbox Exporter v0.30.0 SecOps Network SLA Monitoring GNS3 lab.

Topology:
  SOC-Prometheus (10.160.10.10/24 — Prometheus v3.17.0 :9090 + Blackbox Exporter v0.30.0 :9115)
        | eth0 <-> eth0
  Core-FRR (FRR OSPF Area 0 Core + Incident Fault-Injection Point)
     |-- eth1 (172.16.160.1/24) <-> eth0  DMZ-App (172.16.160.10/24, HTTP :8080/health)
     `-- eth2 (10.160.12.1/30)  <-> eth0  Branch-FRR (OSPF Area 0)
                                              | eth1 (172.16.161.1/24) <-> eth0
                                         Branch-Host (172.16.161.10/24, ICMP SLA target)
  OOB-NAT <-> SOC-Prometheus eth1 [bootstrap only; shut down before verify]

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-prometheus-blackbox-secops-monitoring")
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
    raise RuntimeError(f"Template not found: {candidates}")


def main():
    templates = api("GET", "/templates")
    t_frr = find_template(templates, "FRR - LabForge")
    t_nat = find_template(templates, "NAT")

    existing = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        api("POST", f"/projects/{pid}/open")
    else:
        proj = api("POST", "/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]

    def add_node(tmpl, name, x, y):
        existing_nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
        if name in existing_nodes:
            return existing_nodes[name]
        if tmpl.get("builtin") or tmpl.get("template_type") == "nat":
            return api("POST", f"/projects/{pid}/nodes", {
                "name": name, "node_type": tmpl["template_type"], "compute_id": "local", "x": x, "y": y,
            })
        node = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", {"x": x, "y": y})
        return api("PUT", f"/projects/{pid}/nodes/{node['node_id']}", {"name": name})

    prom = add_node(t_frr, "SOC-Prometheus", -380, -40)
    core = add_node(t_frr, "Core-FRR", -120, -40)
    dmz = add_node(t_frr, "DMZ-App", -120, 140)
    br_rtr = add_node(t_frr, "Branch-FRR", 140, -40)
    br_host = add_node(t_frr, "Branch-Host", 380, -40)
    oob = add_node(t_nat, "OOB-NAT", -380, -220)

    nodes = {n["name"]: n for n in [prom, core, dmz, br_rtr, br_host, oob]}
    links_spec = [
        ("SOC-Prometheus", 0, 0, "Core-FRR", 0, 0),
        ("Core-FRR", 1, 0, "DMZ-App", 0, 0),
        ("Core-FRR", 2, 0, "Branch-FRR", 0, 0),
        ("Branch-FRR", 1, 0, "Branch-Host", 0, 0),
        ("SOC-Prometheus", 1, 0, "OOB-NAT", 0, 0),
    ]
    existing_links = api("GET", f"/projects/{pid}/links")
    existing_pairs = {
        tuple(sorted((n["node_id"], n["adapter_number"], n["port_number"]) for n in lk["nodes"]))
        for lk in existing_links
    }
    for a_name, a_ad, a_pt, b_name, b_ad, b_pt in links_spec:
        ep = tuple(sorted([(nodes[a_name]["node_id"], a_ad, a_pt), (nodes[b_name]["node_id"], b_ad, b_pt)]))
        if ep not in existing_pairs:
            api("POST", f"/projects/{pid}/links", {"nodes": [
                {"node_id": nodes[a_name]["node_id"], "adapter_number": a_ad, "port_number": a_pt},
                {"node_id": nodes[b_name]["node_id"], "adapter_number": b_ad, "port_number": b_pt},
            ]})

    api("POST", f"/projects/{pid}/nodes/start")
    topo = {
        "project_name": PROJECT_NAME,
        "project_id": pid,
        "nodes": [
            {"name": "SOC-Prometheus", "template": t_frr["name"], "interfaces": {"eth0": "10.160.10.10/24"}, "service": "Prometheus v3.17.0 (:9090) + Blackbox Exporter v0.30.0 (:9115)"},
            {"name": "Core-FRR", "template": t_frr["name"], "interfaces": {"lo": "10.160.0.1/32", "eth0": "10.160.10.1/24", "eth1": "172.16.160.1/24", "eth2": "10.160.12.1/30"}, "ospf_area": 0},
            {"name": "DMZ-App", "template": t_frr["name"], "interfaces": {"eth0": "172.16.160.10/24"}, "service": "HTTP :8080/health SLA target"},
            {"name": "Branch-FRR", "template": t_frr["name"], "interfaces": {"lo": "10.160.0.2/32", "eth0": "10.160.12.2/30", "eth1": "172.16.161.1/24"}, "ospf_area": 0},
            {"name": "Branch-Host", "template": t_frr["name"], "interfaces": {"eth0": "172.16.161.10/24"}, "service": "ICMP SLA target"},
        ],
    }
    gns3_dir = ROOT / "gns3"
    gns3_dir.mkdir(parents=True, exist_ok=True)
    (gns3_dir / "topology.json").write_text(json.dumps(topo, indent=2) + "\n")
    print(f"[OK] Lab created & started ({pid})")


if __name__ == "__main__":
    main()
