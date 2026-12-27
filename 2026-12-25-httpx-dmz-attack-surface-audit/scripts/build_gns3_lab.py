#!/usr/bin/env python3
"""
Builds the ProjectDiscovery httpx Routed DMZ Attack-Surface Discovery & Hardening Audit GNS3 lab.

Topology:
  Recon-Scanner (198.51.100.10/24 — ProjectDiscovery httpx v1.13.1)
        | eth0 <-> eth0
  Edge-FRR (FRR OSPF Area 0 + Live nftables DMZ Hardening Perimeter)
        | eth1 (10.150.12.1/30) <-> Gi0/0 (10.150.12.2/30)
  Core-IOSv (Cisco IOSv 15.9.3-M12 QEMU, OSPF Area 0)
        | Gi0/1 (172.16.150.1/24) <-> eth0
  DMZ-Targets (172.16.150.10/24 — :80 Apache, :8080 Swagger, :8443 Hardened TLS, :9090 Prometheus)
  OOB-NAT <-> OOB-SW <-> (Recon-Scanner eth1, Edge-FRR eth2, DMZ-Targets eth1) [bootstrap only]

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-httpx-dmz-attack-surface-audit")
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
    t_sw = find_template(templates, "Ethernet switch")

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

    recon = add_node(t_frr, "Recon-Scanner", -420, -40)
    edge = add_node(t_frr, "Edge-FRR", -140, -40)
    core = add_node(t_iosv, "Core-IOSv", 140, -40)
    dmz = add_node(t_frr, "DMZ-Targets", 420, -40)
    oob_sw = add_node(t_sw, "OOB-SW", 0, -240)
    oob_nat = add_node(t_nat, "OOB-NAT", -260, -240)

    nodes = {n["name"]: n for n in [recon, edge, core, dmz, oob_sw, oob_nat]}

    links_spec = [
        ("Recon-Scanner", 0, 0, "Edge-FRR", 0, 0),
        ("Edge-FRR", 1, 0, "Core-IOSv", 0, 0),
        ("Core-IOSv", 1, 0, "DMZ-Targets", 0, 0),
        ("OOB-NAT", 0, 0, "OOB-SW", 0, 0),
        ("Recon-Scanner", 1, 0, "OOB-SW", 0, 1),
        ("Edge-FRR", 2, 0, "OOB-SW", 0, 2),
        ("DMZ-Targets", 1, 0, "OOB-SW", 0, 3),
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
            {"name": "Recon-Scanner", "template": t_frr["name"], "interfaces": {"eth0": "198.51.100.10/24"}, "tool": "ProjectDiscovery httpx v1.13.1"},
            {"name": "Edge-FRR", "template": t_frr["name"], "interfaces": {"lo": "10.150.0.1/32", "eth0": "198.51.100.1/24", "eth1": "10.150.12.1/30"}, "ospf_area": 0, "security": "nftables dmz_harden (allows ONLY :8443; drops :80, :8080, :9090)"},
            {"name": "Core-IOSv", "template": t_iosv["name"], "interfaces": {"Loopback0": "10.150.0.2/32", "Gi0/0": "10.150.12.2/30", "Gi0/1": "172.16.150.1/24"}, "ospf_area": 0},
            {"name": "DMZ-Targets", "template": t_frr["name"], "interfaces": {"eth0": "172.16.150.10/24"}, "services": [":80 Legacy Apache", ":8080 Swagger Express", ":8443 Hardened HTTPS (TLS)", ":9090 Prometheus Debug"]},
        ],
        "links": [
            {"a": "Recon-Scanner:eth0", "b": "Edge-FRR:eth0", "subnet": "198.51.100.0/24"},
            {"a": "Edge-FRR:eth1", "b": "Core-IOSv:Gi0/0", "subnet": "10.150.12.0/30"},
            {"a": "Core-IOSv:Gi0/1", "b": "DMZ-Targets:eth0", "subnet": "172.16.150.0/24"},
        ],
    }
    gns3_dir = ROOT / "gns3"
    gns3_dir.mkdir(parents=True, exist_ok=True)
    (gns3_dir / "topology.json").write_text(json.dumps(topo, indent=2) + "\n")
    print(f"[OK] Lab created & started. Topology saved to {gns3_dir / 'topology.json'}")


if __name__ == "__main__":
    main()
