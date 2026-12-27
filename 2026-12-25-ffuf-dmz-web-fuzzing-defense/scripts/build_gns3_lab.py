#!/usr/bin/env python3
"""
Builds and wires the ffuf v2.3.0 Web Fuzzing & DMZ nftables Rate-Limit Defense GNS3 lab:
  RedTeam-Fuzzer (198.51.100.10/24) <-> Edge-FW (.100.1 | .190.1) <-> DMZ-WebApp (172.16.190.10:8080)
"""
import json
import os
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-ffuf-dmz-web-fuzzing-defense")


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

    add_node("RedTeam-Fuzzer", -340, 40, tmpl=t_frr)
    add_node("Edge-FW", 0, 40, tmpl=t_frr)
    add_node("DMZ-WebApp", 340, 40, tmpl=t_frr)
    add_node("NAT-SW", -170, -180, builtin_type="ethernet_switch")
    add_node("OOB-NAT", -340, -180, builtin_type="nat")

    links = [
        ("RedTeam-Fuzzer", 0, 0, "Edge-FW", 0, 0),   # 198.51.100.0/24
        ("Edge-FW", 1, 0, "DMZ-WebApp", 0, 0),       # 172.16.190.0/24
        # Temp OOB-NAT (disconnected after package install)
        ("OOB-NAT", 0, 0, "NAT-SW", 0, 0),
        ("RedTeam-Fuzzer", 1, 0, "NAT-SW", 0, 1),
        ("Edge-FW", 2, 0, "NAT-SW", 0, 2),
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
