#!/usr/bin/env python3
"""Build the 4-node CiscoConfParse Multi-Router FRR eBGP Config Compliance Auditor lab in GNS3."""
import json, os, urllib.request

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-ciscoconfparse-multirouter-acl-bgp-audit"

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

    def add_frr(name, x, y, adapters=3):
        n = api("POST", f"/projects/{pid}/templates/{frr_t['template_id']}", {"x": x, "y": y})
        api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", {"name": name, "properties": {"adapters": adapters}})
        return n["node_id"]

    aud = add_frr("CCP-Auditor", 0, -240, 2)
    r1  = add_frr("R1-Edge", -320, 60, 3)
    r2  = add_frr("R2-Core", 0, 60, 4)
    r3  = add_frr("R3-Branch", 320, 60, 3)

    mgmt_sw = api("POST", f"/projects/{pid}/templates/{sw_t['template_id']}", {"x": 0, "y": -90, "compute_id": "local"})["node_id"]
    api("PUT", f"/projects/{pid}/nodes/{mgmt_sw}", {"name": "Mgmt-Switch"})
    oob_sw = api("POST", f"/projects/{pid}/templates/{sw_t['template_id']}", {"x": -220, "y": -240, "compute_id": "local"})["node_id"]
    nat = api("POST", f"/projects/{pid}/templates/{nat_t['template_id']}", {"x": -380, "y": -240, "compute_id": "local"})["node_id"]

    def link(a, ap, b, bp):
        api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": a, "adapter_number": ap, "port_number": 0}, {"node_id": b, "adapter_number": bp, "port_number": 0}]})

    def link_sw(sw, sp, node, ad):
        api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": sw, "adapter_number": 0, "port_number": sp}, {"node_id": node, "adapter_number": ad, "port_number": 0}]})

    link_sw(mgmt_sw, 0, aud, 0)
    link_sw(mgmt_sw, 1, r1, 0)
    link_sw(mgmt_sw, 2, r2, 0)
    link_sw(mgmt_sw, 3, r3, 0)

    link(r1, 1, r2, 1)
    link(r2, 2, r3, 1)

    link_sw(oob_sw, 0, nat, 0)
    link_sw(oob_sw, 1, aud, 1)
    link_sw(oob_sw, 2, r1, 2)
    link_sw(oob_sw, 3, r2, 3)
    link_sw(oob_sw, 4, r3, 2)

    print(f"Created GNS3 project {PROJECT_NAME} ({pid}) with 4 lab nodes + Mgmt-Switch + OOB bootstrap.")

if __name__ == "__main__":
    main()
