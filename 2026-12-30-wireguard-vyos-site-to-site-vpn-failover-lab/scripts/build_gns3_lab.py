#!/usr/bin/env python3
"""
Recreate the 6-node Dual-WAN WireGuard VyOS 1.5 Site-to-Site Failover GNS3 lab from scratch.
Uses GNS3_SERVER env var (default: http://127.0.0.1:3080).
"""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-wireguard-vyos-site-to-site-vpn-failover-lab")
VYOS_TPL = os.environ.get("VYOS_TEMPLATE", "VyOS 1.5-rolling")
IOSV_TPL = os.environ.get("IOSV_TEMPLATE", "Cisco IOSv 15.9.3-M12")
CEOS_TPL = os.environ.get("CEOS_TEMPLATE", "Arista cEOS")
HOST_IMG = os.environ.get("DOCKER_HOST_IMAGE", "alpine:latest")


def api(m: str, p: str, d=None):
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2{p}",
        data=json.dumps(d).encode() if d is not None else None,
        method=m,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        b = r.read()
        return json.loads(b.decode()) if b else {}


def find_tpl(templates, needle):
    t = next((x for x in templates if needle.lower() in x["name"].lower()), None)
    if not t:
        sys.exit(f"Template matching '{needle}' not found on {GNS3_SERVER}")
    return t["template_id"]


def main():
    tpls = api("GET", "/templates")
    t_vyos = find_tpl(tpls, VYOS_TPL)
    t_iosv = find_tpl(tpls, IOSV_TPL)
    t_ceos = find_tpl(tpls, CEOS_TPL)

    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"Created GNS3 project {PROJECT_NAME} ({pid})")

    hq = api("POST", f"/projects/{pid}/nodes", {"name": "HQ-Host", "node_type": "docker", "compute_id": "local", "console_type": "telnet", "x": -480, "y": 0, "properties": {"image": HOST_IMG, "adapters": 1}})
    vy_hq = api("POST", f"/projects/{pid}/templates/{t_vyos}", {"name": "VyOS-HQ", "x": -240, "y": 0})
    isp1 = api("POST", f"/projects/{pid}/templates/{t_iosv}", {"name": "ISP-Primary", "x": 0, "y": -140})
    isp2 = api("POST", f"/projects/{pid}/templates/{t_ceos}", {"name": "ISP-Backup", "x": 0, "y": 140})
    vy_br = api("POST", f"/projects/{pid}/templates/{t_vyos}", {"name": "VyOS-Branch", "x": 240, "y": 0})
    br = api("POST", f"/projects/{pid}/nodes", {"name": "Branch-Host", "node_type": "docker", "compute_id": "local", "console_type": "telnet", "x": 480, "y": 0, "properties": {"image": HOST_IMG, "adapters": 1}})

    for a, pa, b, pb in [
        (hq["node_id"], 0, vy_hq["node_id"], 0),
        (vy_hq["node_id"], 1, isp1["node_id"], 0),
        (vy_br["node_id"], 1, isp1["node_id"], 1),
        (vy_hq["node_id"], 2, isp2["node_id"], 1),
        (vy_br["node_id"], 2, isp2["node_id"], 2),
        (br["node_id"], 0, vy_br["node_id"], 0),
    ]:
        api("POST", f"/projects/{pid}/links", {"nodes": [
            {"node_id": a, "adapter_number": pa, "port_number": 0},
            {"node_id": b, "adapter_number": pb, "port_number": 0},
        ]})
    print("Wired all 6 dual-WAN WireGuard links! Start nodes in GNS3 and apply configs/.")


if __name__ == "__main__":
    main()
