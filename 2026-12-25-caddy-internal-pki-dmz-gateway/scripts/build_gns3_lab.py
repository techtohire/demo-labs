#!/usr/bin/env python3
"""
Creates and wires the 5-node Caddy v2.11.9 Automatic Internal PKI & Active HA Failover GNS3 lab:
  WAN-Client (198.51.100.10) <-> Edge-FRR <-> DMZ Caddy-GW (10.210.20.10) <-> App-SW <-> App-Blue (.11) & App-Green (.12)
"""
import json
import os
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-caddy-internal-pki-dmz-gateway")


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

    add_node("WAN-Client", -420, 40, tmpl=t_frr)
    add_node("Edge-FRR", -120, 40, tmpl=t_frr)
    add_node("Caddy-GW", 140, 40, tmpl=t_frr)
    add_node("App-SW", 140, 220, builtin_type="ethernet_switch")
    add_node("App-Blue", 400, 120, tmpl=t_frr)
    add_node("App-Green", 400, 280, tmpl=t_frr)
    add_node("NAT-SW", -140, -180, builtin_type="ethernet_switch")
    add_node("OOB-NAT", -360, -180, builtin_type="nat")

    links = [
        ("WAN-Client", 0, 0, "Edge-FRR", 0, 0),
        ("Caddy-GW", 0, 0, "Edge-FRR", 1, 0),
        ("Edge-FRR", 2, 0, "App-SW", 0, 0),
        ("App-Blue", 0, 0, "App-SW", 0, 1),
        ("App-Green", 0, 0, "App-SW", 0, 2),
        # Temp OOB-NAT (disconnected cleanly after install)
        ("OOB-NAT", 0, 0, "NAT-SW", 0, 0),
        ("Caddy-GW", 1, 0, "NAT-SW", 0, 1),
        ("WAN-Client", 1, 0, "NAT-SW", 0, 2),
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
