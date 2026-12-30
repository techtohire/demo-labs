#!/usr/bin/env python3
"""Build the 4-node 567-labs/instructor Structured LLM Firewall Change Agent lab in GNS3."""
import json, os, urllib.request

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-instructor-structured-llm-firewall-change-agent"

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

    def add_frr(name, x, y, adapters=4):
        n = api("POST", f"/projects/{pid}/templates/{frr_t['template_id']}", {"x": x, "y": y})
        api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", {"name": name, "properties": {"adapters": adapters}})
        return n["node_id"]

    agent = add_frr("Instructor-NetOps-Agent", -380, -80, 2)
    fw = add_frr("Edge-FRR-FW", -60, -80, 4)
    llm = add_frr("LLM-And-App-DMZ", 280, -80, 2)
    wan = add_frr("WAN-Client", -60, 140, 2)

    oob_sw = api("POST", f"/projects/{pid}/templates/{sw_t['template_id']}", {"x": -60, "y": -260, "compute_id": "local"})["node_id"]
    nat = api("POST", f"/projects/{pid}/templates/{nat_t['template_id']}", {"x": 200, "y": -260, "compute_id": "local"})["node_id"]

    def link(a, ap, b, bp):
        api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": a, "adapter_number": ap, "port_number": 0}, {"node_id": b, "adapter_number": bp, "port_number": 0}]})

    def link_sw(sw, sp, node, ad):
        api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": sw, "adapter_number": 0, "port_number": sp}, {"node_id": node, "adapter_number": ad, "port_number": 0}]})

    link(agent, 0, fw, 0)
    link(fw, 1, llm, 0)
    link(fw, 2, wan, 0)

    link_sw(oob_sw, 0, nat, 0)
    link_sw(oob_sw, 1, agent, 1)
    link_sw(oob_sw, 2, fw, 3)
    link_sw(oob_sw, 3, llm, 1)
    link_sw(oob_sw, 4, wan, 1)

    print(f"Created GNS3 project {PROJECT_NAME} ({pid}) with 4 lab nodes + OOB bootstrap.")

if __name__ == "__main__":
    main()
