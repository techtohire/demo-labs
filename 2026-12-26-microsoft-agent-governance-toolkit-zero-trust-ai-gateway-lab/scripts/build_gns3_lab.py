#!/usr/bin/env python3
"""Build the 6-node Microsoft Agent Governance Toolkit Zero-Trust AI Policy Gateway Lab in GNS3."""
import json
import os
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-microsoft-agent-governance-toolkit-zero-trust-ai-gateway-lab"
)


def api(method: str, path: str, body=None, raw_bytes: bytes = None):
    if raw_bytes is not None:
        data = raw_bytes
        headers = {"Content-Type": "application/octet-stream"}
    elif body is not None:
        data = json.dumps(body).encode()
        headers = {"Content-Type": "application/json"}
    else:
        data = None
        headers = {}
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        if not raw:
            return {}
        try:
            return json.loads(raw.decode())
        except Exception:
            return {"raw": raw.decode(errors="ignore")}


def main():
    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    for req_t in ("FRR - LabForge", "BIRD - LabForge"):
        if req_t not in templates:
            sys.exit(f"ERROR: Required GNS3 template '{req_t}' not found on {GNS3_SERVER}")

    for p in api("GET", "/v2/projects"):
        if p["name"] == PROJECT_NAME:
            print(f"Deleting existing {PROJECT_NAME} ({p['project_id']})...")
            api("POST", f"/v2/projects/{p['project_id']}/nodes/stop")
            api("DELETE", f"/v2/projects/{p['project_id']}")

    proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created project {PROJECT_NAME} ({pid})")

    layout = [
        ("AI-NetOps-Agent", "BIRD - LabForge", -420, -140),
        ("Rogue-Unverified-Agent", "FRR - LabForge", -420, 140),
        ("Agent-LAN-Switch", "Ethernet switch", -220, 0),
        ("Edge-Firewall-FRR", "FRR - LabForge", 0, 20),
        ("AGT-Governance-Gateway", "BIRD - LabForge", 140, -180),
        ("Core-Router-API", "FRR - LabForge", 380, 20),
    ]
    nodes = {}
    for name, tmpl, x, y in layout:
        if tmpl == "Ethernet switch":
            n = api("POST", f"/v2/projects/{pid}/nodes", {
                "name": name, "node_type": "ethernet_switch", "compute_id": "local", "x": x, "y": y
            })
        else:
            n = api("POST", f"/v2/projects/{pid}/templates/{templates[tmpl]}", {"x": x, "y": y})
            api("PUT", f"/v2/projects/{pid}/nodes/{n['node_id']}", {"name": name})
        nodes[name] = n["node_id"]
        print(f"  + Added {name} ({tmpl})")

    bird_ifaces = {
        "AI-NetOps-Agent": "auto eth0\niface eth0 inet static\n\taddress 10.176.10.10\n\tnetmask 255.255.255.0\n\tgateway 10.176.10.1\n",
        "AGT-Governance-Gateway": "auto eth0\niface eth0 inet static\n\taddress 10.176.20.10\n\tnetmask 255.255.255.0\n\tgateway 10.176.20.1\n",
    }
    for name, content in bird_ifaces.items():
        api("POST", f"/v2/projects/{pid}/nodes/{nodes[name]}/files/etc/network/interfaces", raw_bytes=content.encode())

    links = [
        ("AI-NetOps-Agent", 0, 0, "Agent-LAN-Switch", 0, 0),
        ("Rogue-Unverified-Agent", 0, 0, "Agent-LAN-Switch", 0, 1),
        ("Agent-LAN-Switch", 0, 2, "Edge-Firewall-FRR", 0, 0),
        ("Edge-Firewall-FRR", 1, 0, "AGT-Governance-Gateway", 0, 0),
        ("Edge-Firewall-FRR", 2, 0, "Core-Router-API", 0, 0),
    ]
    for a, aa, ap, b, ba, bp in links:
        api("POST", f"/v2/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[a], "adapter_number": aa, "port_number": ap},
                {"node_id": nodes[b], "adapter_number": ba, "port_number": bp},
            ]
        })
        print(f"  + Wired {a} <-> {b}")

    api("POST", f"/v2/projects/{pid}/nodes/start")
    for _ in range(30):
        cur = api("GET", f"/v2/projects/{pid}/nodes")
        if all(n["status"] == "started" for n in cur):
            print("All 6 nodes started successfully.")
            return
        time.sleep(0.5)
    sys.exit("ERROR: Timed out waiting for nodes to start.")


if __name__ == "__main__":
    main()
