#!/usr/bin/env python3
"""Build 4-node gojue/ecapture v2.12.2 eBPF TLS Plaintext Inspection & Containment lab via GNS3 REST API."""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-ecapture-ebpf-tls-plaintext-exfil-inspection-lab"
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


def upload_text(pid: str, nid: str, rel_path: str, content: str):
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2/projects/{pid}/nodes/{nid}/files/{rel_path}",
        data=content.encode(),
        method="POST",
        headers={"Content-Type": "application/octet-stream"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        resp.read()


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
    for req_t in ("FRR - LabForge", "BIRD - LabForge"):
        if req_t not in templates:
            sys.exit(f"ERROR: Required GNS3 template '{req_t}' not found.")

    proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created project {PROJECT_NAME} ({pid})")

    layout = [
        ("App-Client-eCapture", "BIRD - LabForge", -360, 0, "10.182.10.10", "10.182.10.1"),
        ("Edge-Firewall-FRR", "FRR - LabForge", -20, 0, None, None),
        ("Trusted-TLS-API", "FRR - LabForge", 340, -140, None, None),
        ("Rogue-TLS-C2", "FRR - LabForge", 340, 140, None, None),
    ]
    nodes = {}
    for name, tpl, x, y, ip, gw in layout:
        n = api("POST", f"/v2/projects/{pid}/templates/{templates[tpl]}", {"name": name, "x": x, "y": y})
        nodes[name] = n["node_id"]
        if ip:
            iface_cfg = f"auto eth0\niface eth0 inet static\n\taddress {ip}\n\tnetmask 255.255.255.0\n\tgateway {gw}\n"
            upload_text(pid, n["node_id"], "etc/network/interfaces", iface_cfg)
        print(f"  + Added {name} ({tpl})")

    wiring = [
        ("App-Client-eCapture", 0, "Edge-Firewall-FRR", 0),
        ("Edge-Firewall-FRR", 1, "Trusted-TLS-API", 0),
        ("Edge-Firewall-FRR", 2, "Rogue-TLS-C2", 0),
    ]
    for a, aa, b, ba in wiring:
        api(
            "POST",
            f"/v2/projects/{pid}/links",
            {
                "nodes": [
                    {"node_id": nodes[a], "adapter_number": aa, "port_number": 0},
                    {"node_id": nodes[b], "adapter_number": ba, "port_number": 0},
                ]
            },
        )
        print(f"  + Wired {a} <-> {b}")

    api("POST", f"/v2/projects/{pid}/nodes/start")
    print("All 4 nodes started successfully.")


if __name__ == "__main__":
    main()
