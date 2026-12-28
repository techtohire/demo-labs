#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Rebuilds the 5-Node strongSwan IKEv2/IPsec Site-to-Site VPN Lab in GNS3."""
import json
import os
import sys
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-strongswan-ikev2-ipsec-s2s-vpn")
DEMO_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def find_template(name: str) -> str:
    for tpl in api("GET", "/v2/templates"):
        if tpl.get("name") == name:
            return tpl["template_id"]
    raise RuntimeError(f"Required GNS3 template not found: {name}")


def main():
    existing = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        api("POST", f"/v2/projects/{pid}/open")
        nodes = api("GET", f"/v2/projects/{pid}/nodes")
        if len(nodes) >= 7:
            state = {"project_id": pid, "project_name": PROJECT_NAME, "nodes": {n["name"]: n["node_id"] for n in nodes}}
            (DEMO_DIR / "gns3" / "project_state.json").write_text(json.dumps(state, indent=2))
            print(f"[build] Reusing {PROJECT_NAME} ({pid})")
            return
        api("POST", f"/v2/projects/{pid}/close")
        api("DELETE", f"/v2/projects/{pid}")

    tpl_frr = find_template("FRR - LabForge")
    tpl_sw = find_template("Ethernet switch")
    tpl_nat = find_template("NAT")

    proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]

    def add_node(tpl_id: str, name: str, x: int, y: int, adapters=None):
        n = api("POST", f"/v2/projects/{pid}/templates/{tpl_id}", {"x": x, "y": y, "compute_id": "local"})
        upd = {"name": name}
        if adapters is not None:
            upd["properties"] = {"adapters": adapters}
        return api("PUT", f"/v2/projects/{pid}/nodes/{n['node_id']}", upd)

    nodes = {
        "SiteA-Host": add_node(tpl_frr, "SiteA-Host", -480, 0, adapters=2),
        "SiteA-VPN-GW": add_node(tpl_frr, "SiteA-VPN-GW", -240, 0, adapters=3),
        "ISP-WAN-Router": add_node(tpl_frr, "ISP-WAN-Router", 0, 0, adapters=3),
        "SiteB-VPN-GW": add_node(tpl_frr, "SiteB-VPN-GW", 240, 0, adapters=3),
        "SiteB-Host": add_node(tpl_frr, "SiteB-Host", 480, 0, adapters=2),
        "OOB-Switch": add_node(tpl_sw, "OOB-Switch", 0, 260),
        "OOB-NAT": add_node(tpl_nat, "OOB-NAT", 240, 260),
    }

    def link(a, aa, ap, b, ba, bp):
        api("POST", f"/v2/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[a]["node_id"], "adapter_number": aa, "port_number": ap},
                {"node_id": nodes[b]["node_id"], "adapter_number": ba, "port_number": bp},
            ]
        })

    # SiteA-Host eth0 <-> SiteA-VPN-GW eth0 (10.49.10.0/24)
    # SiteA-VPN-GW eth1 <-> ISP-WAN-Router eth0 (198.51.100.0/30)
    # ISP-WAN-Router eth1 <-> SiteB-VPN-GW eth1 (203.0.113.0/30)
    # SiteB-VPN-GW eth0 <-> SiteB-Host eth0 (10.49.20.0/24)
    link("SiteA-Host", 0, 0, "SiteA-VPN-GW", 0, 0)
    link("SiteA-VPN-GW", 1, 0, "ISP-WAN-Router", 0, 0)
    link("ISP-WAN-Router", 1, 0, "SiteB-VPN-GW", 1, 0)
    link("SiteB-VPN-GW", 0, 0, "SiteB-Host", 0, 0)

    # Temporary OOB provisioning links (shut DOWN before verification!)
    link("SiteA-Host", 1, 0, "OOB-Switch", 0, 0)
    link("SiteA-VPN-GW", 2, 0, "OOB-Switch", 0, 1)
    link("ISP-WAN-Router", 2, 0, "OOB-Switch", 0, 2)
    link("SiteB-VPN-GW", 2, 0, "OOB-Switch", 0, 3)
    link("SiteB-Host", 1, 0, "OOB-Switch", 0, 4)
    link("OOB-NAT", 0, 0, "OOB-Switch", 0, 5)

    out = {"project_id": pid, "project_name": PROJECT_NAME, "nodes": {k: v["node_id"] for k, v in nodes.items()}}
    (DEMO_DIR / "gns3" / "project_state.json").write_text(json.dumps(out, indent=2))
    print(f"[build] Created {PROJECT_NAME} ({pid})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[build] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
