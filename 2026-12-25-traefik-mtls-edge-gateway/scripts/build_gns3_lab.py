#!/usr/bin/env python3
"""
Builds the Traefik v3.8.3 Zero-Trust mTLS Edge Gateway, Rate-Limit & IP-Allowlist GNS3 lab.

Topology:
  WAN-Client (198.51.100.10/24 — Authorized mTLS cert + Rogue/No-Cert tests)
        | eth0 <-> eth0
  Edge-FRR (3-Zone Routed Perimeter: WAN .100.1 | GW .20.1 | Backend/Admin .170.1)
     |-- eth1 (10.170.20.1/24)  <-> eth0  Traefik-GW (10.170.20.10/24, Traefik v3.8.3 :8443 mTLS)
     `-- eth2 (172.16.170.1/24) <-> Internal-SW <-> Backend-API (.170.10:8080) & Admin-Jump (.170.20)
  OOB-NAT <-> Traefik-GW eth1 [bootstrap only; shut down before verify]
"""
import json
import os
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-traefik-mtls-edge-gateway")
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
    t_sw = find_template(templates, "Ethernet switch")
    t_nat = find_template(templates, "NAT")

    existing = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        api("POST", f"/projects/{pid}/open")
    else:
        pid = api("POST", "/projects", {"name": PROJECT_NAME})["project_id"]

    def add_node(tmpl, name, x, y):
        existing_nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
        if name in existing_nodes:
            return existing_nodes[name]
        if tmpl.get("builtin") or tmpl.get("template_type") in ("nat", "ethernet_switch"):
            return api("POST", f"/projects/{pid}/nodes", {
                "name": name, "node_type": tmpl["template_type"], "compute_id": "local", "x": x, "y": y,
            })
        node = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", {"x": x, "y": y})
        return api("PUT", f"/projects/{pid}/nodes/{node['node_id']}", {"name": name})

    wan = add_node(t_frr, "WAN-Client", -400, -40)
    edge = add_node(t_frr, "Edge-FRR", -120, -40)
    gw = add_node(t_frr, "Traefik-GW", -120, 140)
    sw = add_node(t_sw, "Internal-SW", 160, -40)
    api_srv = add_node(t_frr, "Backend-API", 400, -140)
    admin = add_node(t_frr, "Admin-Jump", 400, 60)
    oob_sw = add_node(t_sw, "OOB-SW", -120, -240)
    oob = add_node(t_nat, "OOB-NAT", -340, -240)

    nodes = {n["name"]: n for n in [wan, edge, gw, sw, api_srv, admin, oob_sw, oob]}
    links_spec = [
        ("WAN-Client", 0, 0, "Edge-FRR", 0, 0),
        ("Traefik-GW", 0, 0, "Edge-FRR", 1, 0),
        ("Edge-FRR", 2, 0, "Internal-SW", 0, 0),
        ("Backend-API", 0, 0, "Internal-SW", 0, 1),
        ("Admin-Jump", 0, 0, "Internal-SW", 0, 2),
        ("OOB-NAT", 0, 0, "OOB-SW", 0, 0),
        ("Traefik-GW", 1, 0, "OOB-SW", 0, 1),
        ("WAN-Client", 1, 0, "OOB-SW", 0, 2),
        ("Admin-Jump", 1, 0, "OOB-SW", 0, 3),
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
            {"name": "WAN-Client", "interfaces": {"eth0": "198.51.100.10/24"}, "role": "External mTLS Client (Authorized + No-Cert + Burst + /admin tests)"},
            {"name": "Edge-FRR", "interfaces": {"eth0": "198.51.100.1/24", "eth1": "10.170.20.1/24", "eth2": "172.16.170.1/24"}, "role": "3-Zone Router"},
            {"name": "Traefik-GW", "interfaces": {"eth0": "10.170.20.10/24"}, "service": "Traefik v3.8.3 mTLS (:8443), RateLimit (2/s burst 3), IPAllowList & Security Headers"},
            {"name": "Backend-API", "interfaces": {"eth0": "172.16.170.10/24"}, "service": "Protected HTTP :8080 backend"},
            {"name": "Admin-Jump", "interfaces": {"eth0": "172.16.170.20/24"}, "role": "Authorized Internal Admin Host (172.16.170.0/24)"},
        ],
    }
    gns3_dir = ROOT / "gns3"
    gns3_dir.mkdir(parents=True, exist_ok=True)
    (gns3_dir / "topology.json").write_text(json.dumps(topo, indent=2) + "\n")
    print(f"[OK] Lab created & started ({pid})")


if __name__ == "__main__":
    main()
