#!/usr/bin/env python3
import os
import json
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-openconfig-yang-config-state-deviations-validation"


def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=180) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def main():
    templates = api("GET", "/templates")
    frr_t = next((t for t in templates if "frr" in t["name"].lower() and t.get("template_type") == "docker"), None)
    ceos_t = next((t for t in templates if "ceos" in t["name"].lower() and t.get("template_type") == "docker"), None)
    assert all([frr_t, ceos_t]), "Missing required GNS3 templates (FRR, Arista cEOS)!"

    for p in api("GET", "/projects"):
        if p["name"] == PROJECT_NAME:
            api("POST", f"/projects/{p['project_id']}/open", {})
            print("REUSING PROJECT:", p["project_id"])
            return p["project_id"]

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print("CREATED PROJECT:", pid, PROJECT_NAME)

    layout = [
        ("NetOps-YANG-Controller", frr_t, -420, 0),
        ("Edge-FRR-FW", frr_t, -140, 0),
        ("Mgmt-Switch", None, 120, 0),
        ("Arista-cEOS1", ceos_t, 380, -140),
        ("Arista-cEOS2", ceos_t, 380, 140),
        ("WAN-Attacker", frr_t, -140, 220),
    ]
    nodes = {}
    for name, tmpl, x, y in layout:
        if tmpl is None:
            n = api("POST", f"/projects/{pid}/nodes", {
                "name": name,
                "node_type": "ethernet_switch",
                "compute_id": "local",
                "x": x,
                "y": y,
            })
        else:
            n = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", {"x": x, "y": y})
            api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", {"name": name})
        nodes[name] = n["node_id"]
        print("  NODE:", name, n["node_id"])

    links = [
        ("NetOps-YANG-Controller", 0, 0, "Edge-FRR-FW", 0, 0),
        ("Edge-FRR-FW", 1, 0, "Mgmt-Switch", 0, 0),
        ("Mgmt-Switch", 0, 1, "Arista-cEOS1", 0, 0),
        ("Mgmt-Switch", 0, 2, "Arista-cEOS2", 0, 0),
        ("Arista-cEOS1", 1, 0, "Arista-cEOS2", 1, 0),
        ("Edge-FRR-FW", 2, 0, "WAN-Attacker", 0, 0),
    ]
    for a, aa, pa, b, ab, pb in links:
        api("POST", f"/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[a], "adapter_number": aa, "port_number": pa},
                {"node_id": nodes[b], "adapter_number": ab, "port_number": pb},
            ]
        })
        print(f"  LINK: {a}({aa}/{pa}) <-> {b}({ab}/{pb})")

    api("POST", f"/projects/{pid}/nodes/start", {})
    print("STARTED ALL NODES (dual Arista cEOS 4.37.0F booting ~20-35s)")
    return pid


if __name__ == "__main__":
    main()
