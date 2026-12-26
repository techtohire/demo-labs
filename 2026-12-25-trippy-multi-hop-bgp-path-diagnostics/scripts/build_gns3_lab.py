#!/usr/bin/env python3
"""Build the 5-node Trippy Multi-Hop eBGP Network Monitoring GNS3 topology via REST API."""
import json, os, urllib.request

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-trippy-multi-hop-bgp-path-diagnostics"

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3}/v2{path}", data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}

def main():
    existing = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    for p in existing:
        pid = p["project_id"]
        try:
            api("POST", f"/projects/{pid}/nodes/stop")
        except Exception:
            pass
        try:
            api("POST", f"/projects/{pid}/close")
        except Exception:
            pass
        api("DELETE", f"/projects/{pid}")

    tmps = api("GET", "/templates")
    frr_tpl = next(t for t in tmps if t["name"] == "FRR - LabForge")
    nat_tpl = next(t for t in tmps if t["name"] == "NAT")
    sw_tpl = next(t for t in tmps if t["name"] == "Ethernet switch")

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]

    layout = [
        ("NetMon-Trippy-Probe", -420, -60, 2),
        ("R1-Access-FRR",       -140, -60, 4),
        ("R2-Core-FRR",          140, -60, 3),
        ("App-Target-Server",    420, -60, 2),
        ("WAN-Scanner",         -140, 180, 2),
    ]
    nodes = {}
    for name, x, y, adapters in layout:
        n = api("POST", f"/projects/{pid}/templates/{frr_tpl['template_id']}", {"x": x, "y": y, "compute_id": "local"})
        nid = n["node_id"]
        api("PUT", f"/projects/{pid}/nodes/{nid}", {"name": name, "properties": {"adapters": adapters}})
        nodes[name] = nid

    # Temporary OOB bootstrap switch + NAT on highest adapter (removed after setup)
    sw = api("POST", f"/projects/{pid}/templates/{sw_tpl['template_id']}", {"x": 0, "y": -260, "compute_id": "local"})
    api("PUT", f"/projects/{pid}/nodes/{sw['node_id']}", {"name": "OOB-Switch"})
    nat = api("POST", f"/projects/{pid}/templates/{nat_tpl['template_id']}", {"x": 220, "y": -260, "compute_id": "local"})
    api("PUT", f"/projects/{pid}/nodes/{nat['node_id']}", {"name": "OOB-NAT"})

    def link(a_id, a_ad, a_p, b_id, b_ad, b_p):
        api("POST", f"/projects/{pid}/links", {"nodes": [
            {"node_id": a_id, "adapter_number": a_ad, "port_number": a_p},
            {"node_id": b_id, "adapter_number": b_ad, "port_number": b_p},
        ]})

    # Lab data plane links
    link(nodes["NetMon-Trippy-Probe"], 0, 0, nodes["R1-Access-FRR"], 0, 0)
    link(nodes["R1-Access-FRR"],       1, 0, nodes["R2-Core-FRR"],   0, 0)
    link(nodes["R2-Core-FRR"],         1, 0, nodes["App-Target-Server"], 0, 0)
    link(nodes["WAN-Scanner"],         0, 0, nodes["R1-Access-FRR"], 2, 0)

    # OOB bootstrap links
    link(nat["node_id"], 0, 0, sw["node_id"], 0, 0)
    oob_adapters = [
        ("NetMon-Trippy-Probe", 1, 1),
        ("R1-Access-FRR",       3, 2),
        ("R2-Core-FRR",         2, 3),
        ("App-Target-Server",   1, 4),
        ("WAN-Scanner",         1, 5),
    ]
    for name, ad, sw_port in oob_adapters:
        link(nodes[name], ad, 0, sw["node_id"], 0, sw_port)

    print(f"Created GNS3 project {PROJECT_NAME} ({pid}) with 5 lab nodes + OOB bootstrap.")

if __name__ == "__main__":
    main()
