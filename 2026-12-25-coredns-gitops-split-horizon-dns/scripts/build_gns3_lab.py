#!/usr/bin/env python3
"""
Builds and wires the 4-node CoreDNS v1.15.0 GitOps Split-Horizon DNS GNS3 lab:
  CoreDNS-Srv (10.220.10.10) <-> Core-FRR <-> Internal-Host (172.16.220.10) & External-Host (198.51.100.10)
"""
import json
import os
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-coredns-gitops-split-horizon-dns")


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def find_template(templates, name: str):
    for t in templates:
        if t.get("name") == name:
            return t
    raise RuntimeError(f"Template not found: {name}")


def main():
    templates = api("GET", "/templates")
    t_frr = find_template(templates, "FRR - LabForge")

    projs = api("GET", "/projects")
    proj = next((p for p in projs if p["name"] == PROJECT_NAME), None)
    if proj:
        pid = proj["project_id"]
        if proj["status"] != "opened":
            api("POST", f"/projects/{pid}/open", {})
    else:
        proj = api("POST", "/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]

    existing = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    def add_node(name, x, y, tmpl=None, builtin_type=None):
        if name in existing:
            return existing[name]
        if builtin_type:
            n = api("POST", f"/projects/{pid}/nodes", {
                "name": name, "node_type": builtin_type, "compute_id": "local", "x": x, "y": y
            })
        else:
            n = api("POST", f"/projects/{pid}/templates/{tmpl['template_id']}", {"x": x, "y": y})
            if n.get("name") != name:
                n = api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", {"name": name})
        existing[name] = n
        return n

    add_node("CoreDNS-Srv", -360, 40, tmpl=t_frr)
    add_node("Core-FRR", 0, 40, tmpl=t_frr)
    add_node("Internal-Host", 340, -90, tmpl=t_frr)
    add_node("External-Host", 340, 170, tmpl=t_frr)
    add_node("NAT-SW", -180, -210, builtin_type="ethernet_switch")
    add_node("OOB-NAT", -360, -210, builtin_type="nat")

    links = [
        ("CoreDNS-Srv", 0, 0, "Core-FRR", 0, 0),
        ("Core-FRR", 1, 0, "Internal-Host", 0, 0),
        ("Core-FRR", 2, 0, "External-Host", 0, 0),
        # Temp OOB-NAT (disconnected after install)
        ("OOB-NAT", 0, 0, "NAT-SW", 0, 0),
        ("CoreDNS-Srv", 1, 0, "NAT-SW", 0, 1),
        ("Internal-Host", 1, 0, "NAT-SW", 0, 2),
        ("External-Host", 1, 0, "NAT-SW", 0, 3),
    ]

    cur = api("GET", f"/projects/{pid}/links")
    seen = {tuple(sorted((ep["node_id"], ep["adapter_number"], ep["port_number"]) for ep in l["nodes"])) for l in cur}
    for n1, a1, p1, n2, a2, p2 in links:
        key = tuple(sorted([(existing[n1]["node_id"], a1, p1), (existing[n2]["node_id"], a2, p2)]))
        if key not in seen:
            api("POST", f"/projects/{pid}/links", {"nodes": [
                {"node_id": existing[n1]["node_id"], "adapter_number": a1, "port_number": p1},
                {"node_id": existing[n2]["node_id"], "adapter_number": a2, "port_number": p2},
            ]})
            seen.add(key)

    api("POST", f"/projects/{pid}/nodes/start", {})
    time.sleep(3)
    print(f"[OK] Lab created & started ({pid})", flush=True)


if __name__ == "__main__":
    main()
