#!/usr/bin/env python3
"""
Builds the Vector SecOps Telemetry Pipeline GNS3 lab from scratch using the GNS3 REST API.

Topology:
  WAN-Attacker (198.51.100.10/24)
        | eth0 <-> Gi0/0
  Edge-IOSv (Cisco IOSv 15.9.3-M12 QEMU, OSPF Area 0, ACL WAN-IN + UDP/514 syslog)
        | Gi0/1 (10.120.12.1/30) <-> eth0 (10.120.12.2/30)
  Core-FRR (FRR OSPF Area 0 Backbone Router)
     |-- eth1 (172.16.120.1/24) <-> eth0  DMZ-App (172.16.120.10/24, HTTP :8080 -> TCP/5514 logs)
     |-- eth2 (10.120.30.1/24)  <-> eth0  SOC-Vector (10.120.30.10/24, Vector v0.64.0 VRL pipeline)
     `-- eth3 (10.120.40.1/24)  <-> eth0  SOC-SIEM (10.120.40.10/24, HTTP :8080/alerts collector)
  OOB-NAT (NAT) <-> SOC-Vector eth1 (bootstrap package install only; shut down before verify)

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-vector-secops-telemetry-pipeline")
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
    t_iosv = find_template(templates, "Cisco IOSv 15.9.3-M12 (CML)", "Cisco IOSv")
    t_frr = find_template(templates, "FRR - LabForge")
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

    def add_node(tmpl, name, x, y, extra_props=None):
        existing_nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
        if name in existing_nodes:
            return existing_nodes[name]
        if tmpl.get("builtin") or tmpl.get("template_type") == "nat":
            node = api("POST", f"/projects/{pid}/nodes", {
                "name": name,
                "node_type": tmpl["template_type"],
                "compute_id": "local",
                "x": x,
                "y": y,
            })
        else:
            node = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", {"x": x, "y": y})
            upd = {"name": name}
            if extra_props:
                upd["properties"] = extra_props
            node = api("PUT", f"/projects/{pid}/nodes/{node['node_id']}", upd)
        return node

    wan = add_node(t_frr, "WAN-Attacker", -420, -40)
    edge = add_node(t_iosv, "Edge-IOSv", -200, -40)
    core = add_node(t_frr, "Core-FRR", 40, -40)
    dmz = add_node(t_frr, "DMZ-App", 280, -180)
    vec = add_node(t_frr, "SOC-Vector", 280, -40)
    siem = add_node(t_frr, "SOC-SIEM", 280, 120)
    nat = add_node(t_nat, "OOB-NAT", 280, -320)

    nodes = {n["name"]: n for n in [wan, edge, core, dmz, vec, siem, nat]}

    links_spec = [
        ("WAN-Attacker", 0, 0, "Edge-IOSv", 0, 0),
        ("Edge-IOSv", 1, 0, "Core-FRR", 0, 0),
        ("Core-FRR", 1, 0, "DMZ-App", 0, 0),
        ("Core-FRR", 2, 0, "SOC-Vector", 0, 0),
        ("Core-FRR", 3, 0, "SOC-SIEM", 0, 0),
        ("SOC-Vector", 1, 0, "OOB-NAT", 0, 0),
    ]

    existing_links = api("GET", f"/projects/{pid}/links")
    existing_pairs = set()
    for lk in existing_links:
        ep = tuple(sorted((n["node_id"], n["adapter_number"], n["port_number"]) for n in lk["nodes"]))
        existing_pairs.add(ep)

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
            {"name": "WAN-Attacker", "template": t_frr["name"], "interfaces": {"eth0": "198.51.100.10/24"}},
            {"name": "Edge-IOSv", "template": t_iosv["name"], "interfaces": {"Loopback0": "10.120.0.1/32", "Gi0/0": "198.51.100.1/24", "Gi0/1": "10.120.12.1/30"}, "ospf_area": 0},
            {"name": "Core-FRR", "template": t_frr["name"], "interfaces": {"lo": "10.120.0.2/32", "eth0": "10.120.12.2/30", "eth1": "172.16.120.1/24", "eth2": "10.120.30.1/24", "eth3": "10.120.40.1/24"}, "ospf_area": 0},
            {"name": "DMZ-App", "template": t_frr["name"], "interfaces": {"eth0": "172.16.120.10/24"}, "service": "HTTP :8080 -> TCP/5514 JSON telemetry"},
            {"name": "SOC-Vector", "template": t_frr["name"], "interfaces": {"eth0": "10.120.30.10/24"}, "service": "Vector v0.64.0 (UDP/514 Cisco syslog + TCP/5514 DMZ JSON -> VRL -> HTTP :8080/alerts)"},
            {"name": "SOC-SIEM", "template": t_frr["name"], "interfaces": {"eth0": "10.120.40.10/24"}, "service": "SIEM Webhook Receiver (:8080/alerts, :8080/stats)"},
        ],
        "links": [
            {"a": "WAN-Attacker:eth0", "b": "Edge-IOSv:Gi0/0", "subnet": "198.51.100.0/24"},
            {"a": "Edge-IOSv:Gi0/1", "b": "Core-FRR:eth0", "subnet": "10.120.12.0/30"},
            {"a": "Core-FRR:eth1", "b": "DMZ-App:eth0", "subnet": "172.16.120.0/24"},
            {"a": "Core-FRR:eth2", "b": "SOC-Vector:eth0", "subnet": "10.120.30.0/24"},
            {"a": "Core-FRR:eth3", "b": "SOC-SIEM:eth0", "subnet": "10.120.40.0/24"},
        ],
    }
    gns3_dir = ROOT / "gns3"
    gns3_dir.mkdir(parents=True, exist_ok=True)
    (gns3_dir / "topology.json").write_text(json.dumps(topo, indent=2) + "\n")
    print(f"[OK] Lab created & started. Topology saved to {gns3_dir / 'topology.json'}")


if __name__ == "__main__":
    main()
