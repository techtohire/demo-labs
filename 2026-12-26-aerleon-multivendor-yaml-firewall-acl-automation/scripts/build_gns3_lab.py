#!/usr/bin/env python3
import os
import json
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-aerleon-multivendor-yaml-firewall-acl-automation"


def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def main():
    templates = api("GET", "/templates")
    frr_t = next((t for t in templates if "frr" in t["name"].lower() and t.get("template_type") == "docker"), None)
    assert frr_t, "FRR Docker template not found in GNS3!"

    for p in api("GET", "/projects"):
        if p["name"] == PROJECT_NAME:
            api("POST", f"/projects/{p['project_id']}/open", {})
            print("REUSING PROJECT:", p["project_id"])
            return p["project_id"]

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print("CREATED PROJECT:", pid, PROJECT_NAME)

    layout = [
        ("NetOps-Aerleon", -340, 0),
        ("Edge-FRR-FW", -40, 0),
        ("App-Enclave-Host", 260, 0),
        ("WAN-Attacker", -40, 210),
    ]
    nodes = {}
    for name, x, y in layout:
        n = api("POST", f"/projects/{pid}/templates/{frr_t['template_id']}", {"x": x, "y": y})
        api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", {"name": name})
        nodes[name] = n["node_id"]
        print("  NODE:", name, n["node_id"])

    links = [
        ("NetOps-Aerleon", 0, "Edge-FRR-FW", 0),
        ("Edge-FRR-FW", 1, "App-Enclave-Host", 0),
        ("Edge-FRR-FW", 2, "WAN-Attacker", 0),
    ]
    for a, pa, b, pb in links:
        api("POST", f"/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[a], "adapter_number": pa, "port_number": 0},
                {"node_id": nodes[b], "adapter_number": pb, "port_number": 0},
            ]
        })
        print(f"  LINK: {a}:eth{pa} <-> {b}:eth{pb}")

    api("POST", f"/projects/{pid}/nodes/start", {})
    print("STARTED ALL NODES")
    return pid


if __name__ == "__main__":
    main()
