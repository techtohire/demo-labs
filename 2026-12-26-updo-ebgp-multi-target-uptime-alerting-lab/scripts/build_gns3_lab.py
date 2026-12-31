#!/usr/bin/env python3
"""Create the 6-node Owloops/updo v0.6.3 eBGP Multi-Target Uptime & Webhook Alerting GNS3 lab."""
import json
import os
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-updo-ebgp-multi-target-uptime-alerting-lab")


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def main():
    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    if "FRR - LabForge" not in templates:
        sys.exit("Required GNS3 template 'FRR - LabForge' not found.")
    frr_tid = templates["FRR - LabForge"]

    existing = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        api("POST", f"/v2/projects/{pid}/open", {})
        print(f"Opened existing project {PROJECT_NAME} ({pid})")
    else:
        proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"Created project {PROJECT_NAME} ({pid})")

    nodes_spec = [
        ("NOC-Updo-Monitor", -440, -60),
        ("Edge-FRR-AS65581", -160, -60),
        ("Core-FRR-AS65582", 140, -60),
        ("App-Cluster-DMZ", 420, -60),
        ("Webhook-Alert-Sink", -160, 180),
        ("WAN-Attacker", -440, 180),
    ]
    existing_nodes = {n["name"]: n["node_id"] for n in api("GET", f"/v2/projects/{pid}/nodes")}
    node_ids = {}
    for name, x, y in nodes_spec:
        if name in existing_nodes:
            nid = existing_nodes[name]
        else:
            n = api("POST", f"/v2/projects/{pid}/templates/{frr_tid}", {"x": x, "y": y, "name": name})
            nid = n["node_id"]
            if n["name"] != name:
                api("PUT", f"/v2/projects/{pid}/nodes/{nid}", {"name": name})
        node_ids[name] = nid
        print(f"Node ready: {name} ({nid})")

    links_spec = [
        ("NOC-Updo-Monitor", 0, "Edge-FRR-AS65581", 0),
        ("Edge-FRR-AS65581", 1, "Core-FRR-AS65582", 0),
        ("Core-FRR-AS65582", 1, "App-Cluster-DMZ", 0),
        ("Edge-FRR-AS65581", 2, "Webhook-Alert-Sink", 0),
        ("Edge-FRR-AS65581", 3, "WAN-Attacker", 0),
    ]
    cur_links = api("GET", f"/v2/projects/{pid}/links")
    wired = {frozenset((ep["node_id"], ep["adapter_number"]) for ep in lk["nodes"]) for lk in cur_links}
    for a, pa, b, pb in links_spec:
        key = frozenset({(node_ids[a], pa), (node_ids[b], pb)})
        if key not in wired:
            api("POST", f"/v2/projects/{pid}/links", {
                "nodes": [
                    {"node_id": node_ids[a], "adapter_number": pa, "port_number": 0},
                    {"node_id": node_ids[b], "adapter_number": pb, "port_number": 0},
                ]
            })
            print(f"Wired {a}:eth{pa} <-> {b}:eth{pb}")

    api("POST", f"/v2/projects/{pid}/nodes/start", {})
    time.sleep(3.5)
    print(f"All 6 nodes started in {PROJECT_NAME}.")


if __name__ == "__main__":
    main()
