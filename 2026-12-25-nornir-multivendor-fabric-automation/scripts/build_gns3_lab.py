#!/usr/bin/env python3
"""
Creates and wires the 3-Vendor Nornir v3.7.0 Concurrent Automation GNS3 lab:
  Nornir-Ctrl (10.180.99.10) -> Mgmt-SW -> Cisco-IOSv-R1 (.99.11), Arista-cEOS-R2 (.99.12), FRR-R3 (.99.13)
  Data Plane (OSPF Area 0): Cisco-IOSv-R1 Gi0/1 (.12.1/30) <-> Arista-cEOS-R2 Eth1 (.12.2/30)
                            Arista-cEOS-R2 Eth2 (.23.1/30) <-> FRR-R3 eth1 (.23.2/30)
"""
import json
import os
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-nornir-multivendor-fabric-automation")


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def find_template(templates, name: str):
    for t in templates:
        if t.get("name") == name:
            return t
    raise RuntimeError(f"GNS3 template not found: {name}")


def main():
    templates = api("GET", "/templates")
    t_ios = find_template(templates, "Cisco IOSv 15.9.3-M12 (CML)")
    t_ceos = find_template(templates, "Arista cEOS-lab - LabForge")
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

    add_node("Nornir-Ctrl", -360, -180, tmpl=t_frr)
    add_node("Mgmt-SW", 0, -180, builtin_type="ethernet_switch")
    add_node("NAT-SW", -180, -340, builtin_type="ethernet_switch")
    add_node("OOB-NAT", -360, -340, builtin_type="nat")
    add_node("Cisco-IOSv-R1", -320, 120, tmpl=t_ios)
    add_node("Arista-cEOS-R2", 0, 120, tmpl=t_ceos)
    add_node("FRR-R3", 320, 120, tmpl=t_frr)

    links = [
        # OOB Management LAN (10.180.99.0/24)
        ("Nornir-Ctrl", 0, 0, "Mgmt-SW", 0, 0),
        ("Cisco-IOSv-R1", 0, 0, "Mgmt-SW", 0, 1),   # Gi0/0
        ("Arista-cEOS-R2", 0, 0, "Mgmt-SW", 0, 2),  # Management1
        ("FRR-R3", 0, 0, "Mgmt-SW", 0, 3),          # eth0
        # Temp OOB-NAT for initial package install (shut down cleanly after deploy!)
        ("OOB-NAT", 0, 0, "NAT-SW", 0, 0),
        ("Nornir-Ctrl", 1, 0, "NAT-SW", 0, 1),
        ("FRR-R3", 2, 0, "NAT-SW", 0, 2),
        # 3-Vendor OSPF Area 0 Data Plane
        ("Cisco-IOSv-R1", 1, 0, "Arista-cEOS-R2", 1, 0),  # Gi0/1 <-> Ethernet1 (10.180.12.0/30)
        ("Arista-cEOS-R2", 2, 0, "FRR-R3", 1, 0),         # Ethernet2 <-> eth1 (10.180.23.0/30)
    ]

    cur_links = api("GET", f"/projects/{pid}/links")
    seen = {
        tuple(sorted((ep["node_id"], ep["adapter_number"], ep["port_number"]) for ep in l["nodes"]))
        for l in cur_links
    }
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
