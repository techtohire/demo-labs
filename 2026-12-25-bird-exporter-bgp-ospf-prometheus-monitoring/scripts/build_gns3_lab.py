#!/usr/bin/env python3
"""Build the 4-node multi-vendor BIRD 2.14 + FRR eBGP/OSPF Prometheus Monitoring lab in GNS3."""
import json, os, urllib.request

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-bird-exporter-bgp-ospf-prometheus-monitoring"

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"} if data else {}, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else None

def main():
    existing = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        print(f"Reusing existing project {PROJECT_NAME} ({pid})")
        api("POST", f"/projects/{pid}/open", {})
        return

    templates = api("GET", "/templates")
    frr_t = next(t for t in templates if "frr" in t["name"].lower() and t.get("template_type") == "docker")
    nat_t = next(t for t in templates if t["name"] == "NAT")
    sw_t = next(t for t in templates if t["name"].lower() == "ethernet switch")

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]

    def add_node(tmpl, name, x, y, adapters=4):
        n = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", {"x": x, "y": y})
        api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", {"name": name, "properties": {"adapters": adapters}})
        return n["node_id"]

    bird = add_node(frr_t, "BIRD-Edge", -60, -80, 4)
    frr = add_node(frr_t, "FRR-Core", 280, -80, 2)
    mon = add_node(frr_t, "NetOps-Monitor", -380, -80, 2)
    wan = add_node(frr_t, "WAN-Probe", -60, 140, 2)

    oob_sw = api("POST", f"/projects/{pid}/templates/{sw_t['template_id']}", {"x": -60, "y": -260, "compute_id": "local"})["node_id"]
    nat = api("POST", f"/projects/{pid}/templates/{nat_t['template_id']}", {"x": 200, "y": -260, "compute_id": "local"})["node_id"]

    def link(a, ap, b, bp):
        api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": a, "adapter_number": ap, "port_number": 0}, {"node_id": b, "adapter_number": bp, "port_number": 0}]})

    def link_sw(sw, sp, node, ad):
        api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": sw, "adapter_number": 0, "port_number": sp}, {"node_id": node, "adapter_number": ad, "port_number": 0}]})

    # BIRD-Edge: eth0 <-> FRR-Core:eth0, eth1 <-> NetOps-Monitor:eth0, eth2 <-> WAN-Probe:eth0
    link(bird, 0, frr, 0)
    link(bird, 1, mon, 0)
    link(bird, 2, wan, 0)

    link_sw(oob_sw, 0, nat, 0)
    link_sw(oob_sw, 1, bird, 3)
    link_sw(oob_sw, 2, frr, 1)
    link_sw(oob_sw, 3, mon, 1)
    link_sw(oob_sw, 4, wan, 1)

    print(f"Created GNS3 project {PROJECT_NAME} ({pid}) with BIRD-Edge + 3 FRR nodes + OOB bootstrap.")

if __name__ == "__main__":
    main()
