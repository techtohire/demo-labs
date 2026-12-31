#!/usr/bin/env python3
"""
Rebuild the 4-node NVIDIA garak LLM Red-Team & OPNsense 3-Zone Lab in GNS3.
Uses GNS3_SERVER env var (default http://127.0.0.1:3080) — zero hardcoded local paths.
"""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-garak-llm-redteam-findings-reproduced-refuted-lab"


def api(method: str, path: str, body=None):
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw.decode()) if raw else {}


def find_template(templates, needle: str):
    for t in templates:
        if needle.lower() in t["name"].lower():
            return t["template_id"]
    raise RuntimeError(f"GNS3 template containing '{needle}' not found!")


def main():
    templates = api("GET", "/templates")
    t_opnsense = find_template(templates, "OPNsense")
    t_iosv = find_template(templates, "Cisco IOSv 15.9.3-M12")

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created project {PROJECT_NAME} ({pid})")

    scanner = api("POST", f"/projects/{pid}/nodes", {
        "name": "RedTeam-Scanner",
        "node_type": "docker",
        "compute_id": "local",
        "console_type": "telnet",
        "x": -340,
        "y": 0,
        "properties": {"image": os.environ.get("GARAK_IMAGE", "ag-garak-scanner:latest"), "adapters": 1},
    })
    fw = api("POST", f"/projects/{pid}/templates/{t_opnsense}", {"name": "OPNsense-AI-FW", "x": 0, "y": 0})
    llm = api("POST", f"/projects/{pid}/nodes", {
        "name": "NetOps-LLM-Assistant",
        "node_type": "docker",
        "compute_id": "local",
        "console_type": "telnet",
        "x": 340,
        "y": -140,
        "properties": {"image": os.environ.get("LLM_HOST_IMAGE", "ag-dmz-suricata-wazuh:4.10.6"), "adapters": 1},
    })
    router = api("POST", f"/projects/{pid}/templates/{t_iosv}", {"name": "Core-Router-Target", "x": 340, "y": 140})

    links = [
        (scanner["node_id"], 0, fw["node_id"], 0),
        (fw["node_id"], 1, llm["node_id"], 0),
        (fw["node_id"], 2, router["node_id"], 0),
    ]
    for a, pa, b, pb in links:
        api("POST", f"/projects/{pid}/links", {"nodes": [
            {"node_id": a, "adapter_number": pa, "port_number": 0},
            {"node_id": b, "adapter_number": pb, "port_number": 0},
        ]})

    api("POST", f"/projects/{pid}/nodes/start")
    print("Started all 4 nodes. Configure OPNsense-AI-FW, Core-Router-Target, and NetOps-LLM-Assistant per README.md.")


if __name__ == "__main__":
    main()
