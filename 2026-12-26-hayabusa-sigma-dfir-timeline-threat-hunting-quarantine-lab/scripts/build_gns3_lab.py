#!/usr/bin/env python3
"""Build 6-node Yamato-Security/hayabusa v4.6.0 DFIR & Containment lab via GNS3 REST API."""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-hayabusa-sigma-dfir-timeline-threat-hunting-quarantine-lab"
)


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def main():
    existing = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if existing:
        pid = existing["project_id"]
        if existing["status"] != "opened":
            api("POST", f"/v2/projects/{pid}/open")
        api("POST", f"/v2/projects/{pid}/nodes/start")
        print(f"Reopened existing project {PROJECT_NAME} ({pid})")
        return

    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    if "FRR - LabForge" not in templates:
        sys.exit("ERROR: Required GNS3 template 'FRR - LabForge' not found.")
    frr_tid = templates["FRR - LabForge"]

    proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created project {PROJECT_NAME} ({pid})")

    nodes = {}
    layout = [
        ("Hayabusa-SOC-Hunter", "frr", -380, 0),
        ("Edge-Firewall-FRR", "frr", -80, 0),
        ("DMZ-Switch", "switch", 140, 0),
        ("DMZ-App-Clean", "frr", 380, -140),
        ("DMZ-App-Breached", "frr", 380, 140),
        ("External-C2-Drop", "frr", -80, 260),
    ]
    for name, kind, x, y in layout:
        if kind == "switch":
            n = api(
                "POST",
                f"/v2/projects/{pid}/nodes",
                {"name": name, "node_type": "ethernet_switch", "compute_id": "local", "x": x, "y": y},
            )
        else:
            n = api(
                "POST",
                f"/v2/projects/{pid}/templates/{frr_tid}",
                {"name": name, "x": x, "y": y},
            )
        nodes[name] = n["node_id"]
        print(f"  + Added {name}")

    wiring = [
        ("Hayabusa-SOC-Hunter", 0, 0, "Edge-Firewall-FRR", 0, 0),
        ("Edge-Firewall-FRR", 1, 0, "DMZ-Switch", 0, 0),
        ("DMZ-App-Clean", 0, 0, "DMZ-Switch", 0, 1),
        ("DMZ-App-Breached", 0, 0, "DMZ-Switch", 0, 2),
        ("Edge-Firewall-FRR", 2, 0, "External-C2-Drop", 0, 0),
    ]
    for a, aa, ap, b, ba, bp in wiring:
        api(
            "POST",
            f"/v2/projects/{pid}/links",
            {
                "nodes": [
                    {"node_id": nodes[a], "adapter_number": aa, "port_number": ap},
                    {"node_id": nodes[b], "adapter_number": ba, "port_number": bp},
                ]
            },
        )
        print(f"  + Wired {a} <-> {b}")

    api("POST", f"/v2/projects/{pid}/nodes/start")
    print("All 6 nodes started successfully.")


if __name__ == "__main__":
    main()
