#!/usr/bin/env python3
"""Build the 6-node Dual-Path FRR eBGP + mtr-exporter v0.7.0 + Prometheus v3.17.0 GNS3 lab."""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-mtr-exporter-prometheus-historical-bgp-path-monitoring-lab"
)
FRR_TEMPLATE = os.environ.get("FRR_TEMPLATE_NAME", "FRR - LabForge")

NODES = [
    ("Prometheus-TSDB", -420, -140),
    ("MTR-Exporter-Probe", -420, 140),
    ("R1-Edge-FRR", -120, 0),
    ("R2-Primary-FRR", 160, -140),
    ("R3-Backup-FRR", 160, 140),
    ("App-Target-FRR", 420, 0),
]

LINKS = [
    ("Prometheus-TSDB", 0, "R1-Edge-FRR", 0),
    ("MTR-Exporter-Probe", 0, "R1-Edge-FRR", 1),
    ("R1-Edge-FRR", 2, "R2-Primary-FRR", 0),
    ("R1-Edge-FRR", 3, "R3-Backup-FRR", 0),
    ("R2-Primary-FRR", 1, "App-Target-FRR", 0),
    ("R3-Backup-FRR", 1, "App-Target-FRR", 1),
]


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def main():
    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    if FRR_TEMPLATE not in templates:
        sys.exit(f"ERROR: GNS3 template '{FRR_TEMPLATE}' not found on {GNS3_SERVER}")
    frr_tid = templates[FRR_TEMPLATE]

    projects = api("GET", "/v2/projects")
    existing = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if existing:
        pid = existing["project_id"]
        if existing.get("status") != "opened":
            api("POST", f"/v2/projects/{pid}/open")
        print(f"Reusing existing project {PROJECT_NAME} ({pid})")
    else:
        proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"Created project {PROJECT_NAME} ({pid})")

    current_nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    for name, x, y in NODES:
        if name not in current_nodes:
            node = api("POST", f"/v2/projects/{pid}/templates/{frr_tid}", {"name": name, "x": x, "y": y})
            current_nodes[name] = node
            print(f"  + Added {name}")

    existing_pairs = {
        tuple(sorted((ep["node_id"], ep["adapter_number"]) for ep in lnk["nodes"]))
        for lnk in api("GET", f"/v2/projects/{pid}/links")
    }
    for a_n, a_a, b_n, b_a in LINKS:
        a_id, b_id = current_nodes[a_n]["node_id"], current_nodes[b_n]["node_id"]
        pair = tuple(sorted(((a_id, a_a), (b_id, b_a))))
        if pair not in existing_pairs:
            api(
                "POST",
                f"/v2/projects/{pid}/links",
                {
                    "nodes": [
                        {"node_id": a_id, "adapter_number": a_a, "port_number": 0},
                        {"node_id": b_id, "adapter_number": b_a, "port_number": 0},
                    ]
                },
            )
            print(f"  + Wired {a_n}:eth{a_a} <-> {b_n}:eth{b_a}")

    api("POST", f"/v2/projects/{pid}/nodes/start")
    print("All 6 nodes started successfully.")


if __name__ == "__main__":
    main()
