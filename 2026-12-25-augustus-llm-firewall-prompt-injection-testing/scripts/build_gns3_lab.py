#!/usr/bin/env python3
"""Build the 4-node Praetorian Augustus LLM Firewall Prompt-Injection Testing lab in GNS3."""
import json, os, urllib.request

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-augustus-llm-firewall-prompt-injection-testing"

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

    def add_frr(name, x, y, adapters=2):
        n = api("POST", f"/projects/{pid}/templates/{frr_t['template_id']}", {"x": x, "y": y})
        api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", {"name": name, "properties": {"adapters": adapters}})
        return n["node_id"]

    scan = add_frr("AI-SecOps-Scanner", -360, 0, 2)
    fw   = add_frr("Edge-FRR-FW", 0, 0, 4)
    gw   = add_frr("LLM-Guardrail-Gateway", 0, -210, 2)
    llm  = add_frr("Internal-LLM-Server", 360, 0, 2)

    oob_sw = api("POST", f"/projects/{pid}/templates/{sw_t['template_id']}", {"x": -180, "y": 220, "compute_id": "local"})["node_id"]
    nat = api("POST", f"/projects/{pid}/templates/{nat_t['template_id']}", {"x": 180, "y": 220, "compute_id": "local"})["node_id"]

    def link(a, ap, b, bp):
        api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": a, "adapter_number": ap, "port_number": 0}, {"node_id": b, "adapter_number": bp, "port_number": 0}]})

    def link_sw(sw, sp, node, ad):
        api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": sw, "adapter_number": 0, "port_number": sp}, {"node_id": node, "adapter_number": ad, "port_number": 0}]})

    link(scan, 0, fw, 0)
    link(gw, 0, fw, 1)
    link(llm, 0, fw, 2)

    link_sw(oob_sw, 0, nat, 0)
    link_sw(oob_sw, 1, scan, 1)
    link_sw(oob_sw, 2, fw, 3)
    link_sw(oob_sw, 3, gw, 1)
    link_sw(oob_sw, 4, llm, 1)

    print(f"Created GNS3 project {PROJECT_NAME} ({pid}) with 4 lab nodes + OOB bootstrap.")

if __name__ == "__main__":
    main()
