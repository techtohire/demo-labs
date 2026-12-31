#!/usr/bin/env python3
"""
Recreate the OPNsense 3-Zone Stateful Firewall (WAN/DMZ/LAN) GNS3 Lab from scratch.
Uses GNS3_SERVER env var (default: http://127.0.0.1:3080).

Locked Single Attacker WAN Path:
  OPNsense-FW em0 (LAN 10.90.10.1/24)     <-> LAN-Admin-PC (10.90.10.10/24)
  OPNsense-FW em1 (WAN 198.51.100.2/24)   <-> WAN-Attacker (198.51.100.10/24)
  OPNsense-FW em2 (DMZ 10.90.50.1/24)     <-> DMZ-WebApp   (10.90.50.10/24)
"""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-opnsense-stateful-zone-firewall-dmz-nat-pf-states-lab")
OPNSENSE_TEMPLATE = os.environ.get("OPNSENSE_TEMPLATE", "OPNsense (OpenNGFW build)")
DOCKER_HOST_IMAGE = os.environ.get("DOCKER_HOST_IMAGE", "alpine:latest")


def api(method: str, path: str, data=None):
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2{path}",
        data=json.dumps(data).encode() if data is not None else None,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read()
        return json.loads(body.decode()) if body else {}


def main():
    templates = api("GET", "/templates")
    opn = next((t for t in templates if OPNSENSE_TEMPLATE.lower() in t["name"].lower()), None)
    if not opn:
        sys.exit(f"OPNsense template matching '{OPNSENSE_TEMPLATE}' not found on {GNS3_SERVER}")

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created GNS3 project {PROJECT_NAME} ({pid})")

    fw = api("POST", f"/projects/{pid}/templates/{opn['template_id']}", {"name": "OPNsense-FW", "x": 0, "y": 0})
    lan_pc = api("POST", f"/projects/{pid}/nodes", {
        "name": "LAN-Admin-PC", "node_type": "docker", "compute_id": "local",
        "console_type": "telnet", "x": -340, "y": 140,
        "properties": {"image": DOCKER_HOST_IMAGE, "adapters": 1},
    })
    wan_att = api("POST", f"/projects/{pid}/nodes", {
        "name": "WAN-Attacker", "node_type": "docker", "compute_id": "local",
        "console_type": "telnet", "x": 0, "y": -220,
        "properties": {"image": DOCKER_HOST_IMAGE, "adapters": 1},
    })
    dmz_web = api("POST", f"/projects/{pid}/nodes", {
        "name": "DMZ-WebApp", "node_type": "docker", "compute_id": "local",
        "console_type": "telnet", "x": 340, "y": 140,
        "properties": {"image": DOCKER_HOST_IMAGE, "adapters": 1},
    })

    api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": fw["node_id"], "adapter_number": 0, "port_number": 0}, {"node_id": lan_pc["node_id"], "adapter_number": 0, "port_number": 0}]})
    api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": fw["node_id"], "adapter_number": 1, "port_number": 0}, {"node_id": wan_att["node_id"], "adapter_number": 0, "port_number": 0}]})
    api("POST", f"/projects/{pid}/links", {"nodes": [{"node_id": fw["node_id"], "adapter_number": 2, "port_number": 0}, {"node_id": dmz_web["node_id"], "adapter_number": 0, "port_number": 0}]})
    print("Wired all 3 zones (em0=LAN, em1=WAN, em2=DMZ). Start nodes in GNS3 and follow README.md!")


if __name__ == "__main__":
    main()
