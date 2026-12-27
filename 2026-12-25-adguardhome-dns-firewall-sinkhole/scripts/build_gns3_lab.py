#!/usr/bin/env python3
"""
Builds the AdGuard Home Enterprise DNS Firewall, C2 Sinkhole & Anti-Bypass Lab in GNS3.

Topology:
  Corp-Client (172.16.130.10/24)
        | eth0 <-> eth1
  Edge-FRR (FRR OSPF Area 0 + Anti-Bypass nftables DNS Guard)
     |-- eth2 (10.130.20.1/24)  <-> eth0  AdGuard-DNS (10.130.20.53/24, AdGuard Home v1.0.3)
     `-- eth0 (10.130.12.1/30)  <-> Gi0/0 WAN-IOSv (Cisco IOSv 15.9.3-M12 QEMU, OSPF Area 0)
                                              | Gi0/1 (198.51.100.1/24) <-> eth0
                                         Upstream-DNS (198.51.100.53/24, Authoritative RFC 1035 DNS)
  OOB-NAT <-> OOB-SW <-> (AdGuard-DNS eth1, Edge-FRR eth3) [bootstrap only; shut down before verify]

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import json
import os
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-adguardhome-dns-firewall-sinkhole")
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

    client = add_node(t_frr, "Corp-Client", -420, -40)
    edge = add_node(t_frr, "Edge-FRR", -140, -40)
    adg = add_node(t_frr, "AdGuard-DNS", -140, 140)
    wan = add_node(t_iosv, "WAN-IOSv", 140, -40)
    updns = add_node(t_frr, "Upstream-DNS", 400, -40)
    oob_sw = add_node(t_sw, "OOB-SW", -140, -240)
    oob_nat = add_node(t_nat, "OOB-NAT", -340, -240)

    nodes = {n["name"]: n for n in [client, edge, adg, wan, updns, oob_sw, oob_nat]}

    links_spec = [
        ("Corp-Client", 0, 0, "Edge-FRR", 1, 0),
        ("AdGuard-DNS", 0, 0, "Edge-FRR", 2, 0),
        ("Edge-FRR", 0, 0, "WAN-IOSv", 0, 0),
        ("WAN-IOSv", 1, 0, "Upstream-DNS", 0, 0),
        ("OOB-NAT", 0, 0, "OOB-SW", 0, 0),
        ("Edge-FRR", 3, 0, "OOB-SW", 0, 1),
        ("AdGuard-DNS", 1, 0, "OOB-SW", 0, 2),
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
            {"name": "Corp-Client", "template": t_frr["name"], "interfaces": {"eth0": "172.16.130.10/24"}, "dns": "10.130.20.53"},
            {"name": "AdGuard-DNS", "template": t_frr["name"], "interfaces": {"eth0": "10.130.20.53/24"}, "service": "AdGuard Home v1.0.3 DNS Firewall & C2 Sinkhole (:53, :3000)"},
            {"name": "Edge-FRR", "template": t_frr["name"], "interfaces": {"lo": "10.130.0.1/32", "eth0": "10.130.12.1/30", "eth1": "172.16.130.1/24", "eth2": "10.130.20.1/24"}, "ospf_area": 0, "security": "nftables anti-bypass DNS guard (drops direct LAN->WAN UDP/TCP 53 & DoT 853)"},
            {"name": "WAN-IOSv", "template": t_iosv["name"], "interfaces": {"Loopback0": "10.130.0.2/32", "Gi0/0": "10.130.12.2/30", "Gi0/1": "198.51.100.1/24"}, "ospf_area": 0},
            {"name": "Upstream-DNS", "template": t_frr["name"], "interfaces": {"eth0": "198.51.100.53/24"}, "service": "Authoritative RFC 1035 Upstream DNS (:53)"},
        ],
        "links": [
            {"a": "Corp-Client:eth0", "b": "Edge-FRR:eth1", "subnet": "172.16.130.0/24"},
            {"a": "AdGuard-DNS:eth0", "b": "Edge-FRR:eth2", "subnet": "10.130.20.0/24"},
            {"a": "Edge-FRR:eth0", "b": "WAN-IOSv:Gi0/0", "subnet": "10.130.12.0/30"},
            {"a": "WAN-IOSv:Gi0/1", "b": "Upstream-DNS:eth0", "subnet": "198.51.100.0/24"},
        ],
    }
    gns3_dir = ROOT / "gns3"
    gns3_dir.mkdir(parents=True, exist_ok=True)
    (gns3_dir / "topology.json").write_text(json.dumps(topo, indent=2) + "\n")
    print(f"[OK] Lab created & started. Topology saved to {gns3_dir / 'topology.json'}")


if __name__ == "__main__":
    main()
