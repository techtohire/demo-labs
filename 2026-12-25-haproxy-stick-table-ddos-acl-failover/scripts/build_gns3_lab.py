#!/usr/bin/env python3
"""Create the 6-node GNS3 HAProxy Edge Defense (Stick-Table Rate Limit, ACLs & Live Failover) lab."""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-haproxy-stick-table-ddos-acl-failover"


def api(path, method="GET", data=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def find_template(name):
    for t in api("/templates"):
        if t["name"] == name:
            return t["template_id"]
    raise RuntimeError(f"GNS3 template not found: {name}")


def main():
    for p in api("/projects"):
        if p["name"] == PROJECT_NAME:
            print(f"Project {PROJECT_NAME} already exists ({p['project_id']}); opening and starting nodes...")
            api(f"/projects/{p['project_id']}/open", method="POST")
            api(f"/projects/{p['project_id']}/nodes/start", method="POST")
            return

    proj = api("/projects", method="POST", data={"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created project {PROJECT_NAME} ({pid})")

    frr_tid = find_template("FRR - LabForge")
    nat_tid = find_template("NAT")

    layout = [
        ("Client-Attacker", frr_tid, -380, 0),
        ("Edge-FRR-FW", frr_tid, -40, 0),
        ("HAProxy-Edge", frr_tid, 260, -180),
        ("Backend-A", frr_tid, 340, 20),
        ("Backend-B", frr_tid, 340, 200),
        ("OOB-NAT", nat_tid, 260, -340),
    ]
    nodes = {}
    for name, tid, x, y in layout:
        node = api(
            f"/projects/{pid}/templates/{tid}",
            method="POST",
            data={"name": name, "x": x, "y": y, "compute_id": "local"},
        )
        nodes[name] = node["node_id"]
        print(f"Added node {name} ({node['node_id']})")

    links = [
        ("Client-Attacker", 0, 0, "Edge-FRR-FW", 0, 0),
        ("Edge-FRR-FW", 1, 0, "HAProxy-Edge", 0, 0),
        ("Edge-FRR-FW", 2, 0, "Backend-A", 0, 0),
        ("Edge-FRR-FW", 3, 0, "Backend-B", 0, 0),
        ("HAProxy-Edge", 1, 0, "OOB-NAT", 0, 0),
    ]
    for a, aa, ap, b, ba, bp in links:
        api(
            f"/projects/{pid}/links",
            method="POST",
            data={
                "nodes": [
                    {"node_id": nodes[a], "adapter_number": aa, "port_number": ap},
                    {"node_id": nodes[b], "adapter_number": ba, "port_number": bp},
                ]
            },
        )
        print(f"Wired {a} ({aa}/{ap}) <-> {b} ({ba}/{bp})")

    api(f"/projects/{pid}/nodes/start", method="POST")
    print(f"All nodes started in project {PROJECT_NAME} ({pid})")


if __name__ == "__main__":
    main()
