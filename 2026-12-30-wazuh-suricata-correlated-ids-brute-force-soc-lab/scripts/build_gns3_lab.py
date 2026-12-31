#!/usr/bin/env python3
"""
Recreate the Wazuh 4.10.6 + Host-Based Suricata 7 + Cisco IOSv/IOSvL2 GNS3 lab from scratch.

Usage:
  export GNS3_SERVER=http://127.0.0.1:3080
  python3 scripts/build_gns3_lab.py
"""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
API = f"{GNS3_SERVER}/v2"
PROJECT_NAME = "ag-demo-wazuh-suricata-correlated-ids-brute-force-soc-lab"
SOC_BRIDGE = os.environ.get("SOC_BRIDGE", "br-soc-m05")


def api(method: str, path: str, payload=None):
    req = urllib.request.Request(
        API + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def find_template(templates, needle: str) -> str:
    for t in templates:
        if needle.lower() in t.get("name", "").lower():
            return t["template_id"]
    raise RuntimeError(f"GNS3 template containing '{needle}' not found on {GNS3_SERVER}")


def main():
    templates = api("GET", "/templates")
    t_iosv = find_template(templates, "Cisco IOSv 15.9")
    t_iosvl2 = find_template(templates, "Cisco IOSvL2")
    t_cloud = find_template(templates, "Cloud")

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created GNS3 project '{PROJECT_NAME}' ({pid})")

    fw = api("POST", f"/projects/{pid}/templates/{t_iosv}", {"name": "Cisco-DMZ-FW", "x": 0, "y": -80})
    sw = api("POST", f"/projects/{pid}/templates/{t_iosvl2}", {"name": "Cisco-DMZ-SW", "x": 0, "y": 100})
    dmz = api("POST", f"/projects/{pid}/nodes", {
        "name": "DMZ-App-Server", "node_type": "docker", "compute_id": "local",
        "console_type": "telnet", "x": -220, "y": 240,
        "properties": {"image": "ag-dmz-suricata-wazuh:4.10.6", "adapters": 1},
    })
    corp = api("POST", f"/projects/{pid}/nodes", {
        "name": "Corp-Client", "node_type": "docker", "compute_id": "local",
        "console_type": "telnet", "x": 220, "y": 240,
        "properties": {"image": "ag-wan-attacker:latest", "adapters": 1},
    })
    attacker = api("POST", f"/projects/{pid}/nodes", {
        "name": "WAN-Attacker", "node_type": "docker", "compute_id": "local",
        "console_type": "telnet", "x": -300, "y": -80,
        "properties": {"image": "ag-wan-attacker:latest", "adapters": 1},
    })
    cloud = api("POST", f"/projects/{pid}/templates/{t_cloud}", {
        "name": "SOC-Wazuh-Net", "compute_id": "local", "x": 300, "y": -80,
    })

    ports = cloud.get("properties", {}).get("ports_mapping", [])
    c_port = next((p["port_number"] for p in ports if p.get("interface") == SOC_BRIDGE), None)
    if c_port is None:
        c_port = len(ports)
        ports.append({"name": SOC_BRIDGE, "type": "ethernet", "interface": SOC_BRIDGE, "port_number": c_port})
        api("PUT", f"/projects/{pid}/nodes/{cloud['node_id']}", {"properties": {"ports_mapping": ports}})

    def link(n1, a1, p1, n2, a2, p2):
        api("POST", f"/projects/{pid}/links", {"nodes": [
            {"node_id": n1["node_id"], "adapter_number": a1, "port_number": p1},
            {"node_id": n2["node_id"], "adapter_number": a2, "port_number": p2},
        ]})

    link(fw, 0, 0, cloud, 0, c_port)
    link(fw, 1, 0, sw, 0, 0)
    link(fw, 2, 0, attacker, 0, 0)
    link(sw, 1, 0, dmz, 0, 0)
    link(sw, 2, 0, corp, 0, 0)
    print("Topology wired cleanly. Apply configs/cisco-dmz-fw.cfg and configs/cisco-dmz-sw.cfg after starting nodes.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
