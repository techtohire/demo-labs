#!/usr/bin/env python3
"""
Builds and wires the Grafana Loki v3.7.11 SecOps LogQL Ingestion & Ruler Alerting GNS3 lab:
  SOC-Loki (10.200.10.10/24) <-> Core-FRR (.10.1 | .200.1 | .100.1) <-> DMZ-App (172.16.200.10/24) & WAN-Attacker (198.51.100.10/24)
"""
import json
import os
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-loki-secops-logql-alerting")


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

    add_node("SOC-Loki", -360, 40, tmpl=t_frr)
    add_node("Core-FRR", 0, 40, tmpl=t_frr)
    add_node("DMZ-App", 340, -90, tmpl=t_frr)
    add_node("WAN-Attacker", 340, 170, tmpl=t_frr)
    add_node("NAT-SW", -180, -210, builtin_type="ethernet_switch")
    add_node("OOB-NAT", -360, -210, builtin_type="nat")

    links = [
        ("SOC-Loki", 0, 0, "Core-FRR", 0, 0),       # 10.200.10.0/24
        ("Core-FRR", 1, 0, "DMZ-App", 0, 0),        # 172.16.200.0/24
        ("Core-FRR", 2, 0, "WAN-Attacker", 0, 0),   # 198.51.100.0/24
        # Temp OOB-NAT (shut down cleanly after package install)
        ("OOB-NAT", 0, 0, "NAT-SW", 0, 0),
        ("SOC-Loki", 1, 0, "NAT-SW", 0, 1),
        ("WAN-Attacker", 1, 0, "NAT-SW", 0, 2),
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
