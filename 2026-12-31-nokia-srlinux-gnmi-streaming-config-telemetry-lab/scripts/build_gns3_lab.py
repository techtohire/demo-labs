#!/usr/bin/env python3
"""
Recreate the 4-node Nokia SR Linux + Arista cEOS gNMI Atomic Config Push Lab in GNS3.
Uses GNS3_SERVER env var (default http://127.0.0.1:3080) — zero hardcoded local paths.
"""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-nokia-srlinux-gnmi-streaming-config-telemetry-lab"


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
    t_srl = find_template(templates, "Nokia SR Linux")
    t_ceos = find_template(templates, "Arista cEOS")

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created project {PROJECT_NAME} ({pid})")

    host_a = api("POST", f"/projects/{pid}/nodes", {
        "name": "host-a", "node_type": "docker", "compute_id": "local",
        "console_type": "telnet", "x": -380, "y": 0,
        "properties": {"image": os.environ.get("HOST_IMAGE", "ag-dmz-suricata-wazuh:4.10.6"), "adapters": 1},
    })
    srl = api("POST", f"/projects/{pid}/templates/{t_srl}", {"name": "srl-leaf-1", "x": -120, "y": 0})
    spine = api("POST", f"/projects/{pid}/templates/{t_ceos}", {"name": "arista-spine-1", "x": 140, "y": 0})
    host_b = api("POST", f"/projects/{pid}/nodes", {
        "name": "host-b", "node_type": "docker", "compute_id": "local",
        "console_type": "telnet", "x": 380, "y": 0,
        "properties": {"image": os.environ.get("HOST_IMAGE", "ag-dmz-suricata-wazuh:4.10.6"), "adapters": 1},
    })

    # srl-leaf-1: adapter 1 = e1-1 (to Arista Et1), adapter 2 = e1-2 (to host-a)
    # arista-spine-1: adapter 1 = Et1 (to SRL e1-1), adapter 2 = Et2 (to host-b)
    for a, pa, b, pb in [
        (host_a["node_id"], 0, srl["node_id"], 2),
        (srl["node_id"], 1, spine["node_id"], 1),
        (spine["node_id"], 2, host_b["node_id"], 0),
    ]:
        api("POST", f"/projects/{pid}/links", {"nodes": [
            {"node_id": a, "adapter_number": pa, "port_number": 0},
            {"node_id": b, "adapter_number": pb, "port_number": 0},
        ]})

    api("POST", f"/projects/{pid}/nodes/start")
    print("Started all 4 nodes. Apply configs/srl-leaf-1.cli and configs/arista-spine-1.cfg per README.md.")


if __name__ == "__main__":
    main()
