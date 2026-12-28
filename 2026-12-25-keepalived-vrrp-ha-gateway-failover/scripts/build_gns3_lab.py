#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Recreates the Keepalived VRRP HA Gateway Failover lab in GNS3.

Uses the local GNS3 REST API (GNS3_SERVER env var, default http://127.0.0.1:3080).
Never modifies pre-existing GNS3 projects.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-keepalived-vrrp-ha-gateway-failover")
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
        proj = existing[0]
        print(f"[build] Reusing existing project {PROJECT_NAME} ({proj['project_id']})")
        api("POST", f"/v2/projects/{proj['project_id']}/open")
        pid = proj["project_id"]
        nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
        out = {"project_id": pid, "project_name": PROJECT_NAME, "nodes": {k: v["node_id"] for k, v in nodes.items()}}
        (DEMO_DIR / "gns3" / "project_state.json").write_text(json.dumps(out, indent=2))
        print(json.dumps(out, indent=2))
        return

    tpl_frr = find_template("FRR - LabForge")
    tpl_sw = find_template("Ethernet switch")
    tpl_nat = find_template("NAT")

    proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"[build] Created project {PROJECT_NAME} ({pid})")

    def add_node(tpl_id: str, name: str, x: int, y: int, adapters=None):
        n = api("POST", f"/v2/projects/{pid}/templates/{tpl_id}", {"x": x, "y": y, "compute_id": "local"})
        upd = {"name": name}
        if adapters is not None:
            upd["properties"] = {"adapters": adapters}
        n = api("PUT", f"/v2/projects/{pid}/nodes/{n['node_id']}", upd)
        return n

    nodes = {
        "LAN-Host": add_node(tpl_frr, "LAN-Host", -420, 0, adapters=2),
        "LAN-Switch": add_node(tpl_sw, "LAN-Switch", -220, 0),
        "GW-Primary": add_node(tpl_frr, "GW-Primary", 0, -140, adapters=3),
        "GW-Backup": add_node(tpl_frr, "GW-Backup", 0, 140, adapters=3),
        "WAN-Switch": add_node(tpl_sw, "WAN-Switch", 220, 0),
        "Upstream-App": add_node(tpl_frr, "Upstream-App", 420, 0, adapters=2),
        "OOB-Switch": add_node(tpl_sw, "OOB-Switch", 0, 320),
        "OOB-NAT": add_node(tpl_nat, "OOB-NAT", 220, 320),
    }

    def link(a_name, a_adapter, a_port, b_name, b_adapter, b_port):
        api("POST", f"/v2/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[a_name]["node_id"], "adapter_number": a_adapter, "port_number": a_port},
                {"node_id": nodes[b_name]["node_id"], "adapter_number": b_adapter, "port_number": b_port},
            ]
        })

    # LAN segment (10.38.10.0/24 — Floating VRRP VIP 10.38.10.1/24)
    link("LAN-Host", 0, 0, "LAN-Switch", 0, 0)
    link("GW-Primary", 0, 0, "LAN-Switch", 0, 1)
    link("GW-Backup", 0, 0, "LAN-Switch", 0, 2)

    # WAN segment (172.16.38.0/24 — SNAT GW-Primary .2 / GW-Backup .3 -> Upstream-App .10)
    link("GW-Primary", 1, 0, "WAN-Switch", 0, 0)
    link("GW-Backup", 1, 0, "WAN-Switch", 0, 1)
    link("Upstream-App", 0, 0, "WAN-Switch", 0, 2)

    # Temporary OOB setup plane (shut down before verification!)
    link("LAN-Host", 1, 0, "OOB-Switch", 0, 0)
    link("GW-Primary", 2, 0, "OOB-Switch", 0, 1)
    link("GW-Backup", 2, 0, "OOB-Switch", 0, 2)
    link("Upstream-App", 1, 0, "OOB-Switch", 0, 3)
    link("OOB-NAT", 0, 0, "OOB-Switch", 0, 4)

    out = {"project_id": pid, "project_name": PROJECT_NAME, "nodes": {k: v["node_id"] for k, v in nodes.items()}}
    (DEMO_DIR / "gns3" / "project_state.json").write_text(json.dumps(out, indent=2))
    print("[build] Topology wired successfully:")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[build] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
