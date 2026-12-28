#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Recreates the ExaBGP Programmatic BGP Anycast Failover lab in GNS3."""
import json
import os
import sys
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-exabgp-programmatic-bgp-anycast-failover")
DEMO_DIR = Path(__file__).resolve().parent.parent


def api(method: str, path: str, payload=None):
    url = f"{GNS3_SERVER}{path}"
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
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
        nodes = {n["name"]: n["node_id"] for n in api("GET", f"/v2/projects/{pid}/nodes")}
        (DEMO_DIR / "gns3" / "project_state.json").write_text(json.dumps({"project_id": pid, "project_name": PROJECT_NAME, "nodes": nodes}, indent=2))
        print(f"[build] Reusing {PROJECT_NAME} ({pid})")
        return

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
        "Client-Host": add_node(tpl_frr, "Client-Host", -360, 0, adapters=2),
        "Core-FRR-Router": add_node(tpl_frr, "Core-FRR-Router", -100, 0, adapters=3),
        "Peering-Switch": add_node(tpl_sw, "Peering-Switch", 120, 0),
        "Anycast-Edge-A": add_node(tpl_frr, "Anycast-Edge-A", 340, -140, adapters=2),
        "Anycast-Edge-B": add_node(tpl_frr, "Anycast-Edge-B", 340, 140, adapters=2),
        "OOB-Switch": add_node(tpl_sw, "OOB-Switch", 0, 280),
        "OOB-NAT": add_node(tpl_nat, "OOB-NAT", 240, 280),
    }

    def link(a, aa, ap, b, ba, bp):
        api("POST", f"/v2/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[a]["node_id"], "adapter_number": aa, "port_number": ap},
                {"node_id": nodes[b]["node_id"], "adapter_number": ba, "port_number": bp},
            ]
        })

    # Client LAN (10.42.10.0/24)
    link("Client-Host", 0, 0, "Core-FRR-Router", 0, 0)

    # BGP Anycast Peering Fabric (172.16.42.0/24)
    link("Core-FRR-Router", 1, 0, "Peering-Switch", 0, 0)
    link("Anycast-Edge-A", 0, 0, "Peering-Switch", 0, 1)
    link("Anycast-Edge-B", 0, 0, "Peering-Switch", 0, 2)

    # Temporary OOB setup plane (shut down before verification)
    link("Client-Host", 1, 0, "OOB-Switch", 0, 0)
    link("Core-FRR-Router", 2, 0, "OOB-Switch", 0, 1)
    link("Anycast-Edge-A", 1, 0, "OOB-Switch", 0, 2)
    link("Anycast-Edge-B", 1, 0, "OOB-Switch", 0, 3)
    link("OOB-NAT", 0, 0, "OOB-Switch", 0, 4)

    out = {"project_id": pid, "project_name": PROJECT_NAME, "nodes": {k: v["node_id"] for k, v in nodes.items()}}
    (DEMO_DIR / "gns3" / "project_state.json").write_text(json.dumps(out, indent=2))
    print(f"[build] Created {PROJECT_NAME} ({pid})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[build] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
