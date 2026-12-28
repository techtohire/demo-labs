#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Recreates the dnsx Split-Horizon DNS Recon & Hardening lab in GNS3.

Uses GNS3 REST API (GNS3_SERVER env var, default http://127.0.0.1:3080).
Never modifies pre-existing GNS3 projects.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-dnsx-split-horizon-dns-recon-audit")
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
        pid = proj["project_id"]
        api("POST", f"/v2/projects/{pid}/open")
        nodes = {n["name"]: n["node_id"] for n in api("GET", f"/v2/projects/{pid}/nodes")}
        out = {"project_id": pid, "project_name": PROJECT_NAME, "nodes": nodes}
        (DEMO_DIR / "gns3" / "project_state.json").write_text(json.dumps(out, indent=2))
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
        "Audit-Scanner": add_node(tpl_frr, "Audit-Scanner", -340, 0, adapters=2),
        "Edge-FRR-FW": add_node(tpl_frr, "Edge-FRR-FW", 0, 0, adapters=4),
        "DMZ-DNS": add_node(tpl_frr, "DMZ-DNS", 340, -140, adapters=2),
        "Internal-DNS": add_node(tpl_frr, "Internal-DNS", 340, 140, adapters=2),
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

    # 3 Routed Zones: WAN (10.39.30.0/24), DMZ (172.16.39.0/24), Internal (10.39.20.0/24)
    link("Audit-Scanner", 0, 0, "Edge-FRR-FW", 0, 0)
    link("DMZ-DNS", 0, 0, "Edge-FRR-FW", 1, 0)
    link("Internal-DNS", 0, 0, "Edge-FRR-FW", 2, 0)

    # Temp OOB setup plane (shut down before tests)
    link("Audit-Scanner", 1, 0, "OOB-Switch", 0, 0)
    link("Edge-FRR-FW", 3, 0, "OOB-Switch", 0, 1)
    link("DMZ-DNS", 1, 0, "OOB-Switch", 0, 2)
    link("Internal-DNS", 1, 0, "OOB-Switch", 0, 3)
    link("OOB-NAT", 0, 0, "OOB-Switch", 0, 4)

    out = {"project_id": pid, "project_name": PROJECT_NAME, "nodes": {k: v["node_id"] for k, v in nodes.items()}}
    (DEMO_DIR / "gns3" / "project_state.json").write_text(json.dumps(out, indent=2))
    print(f"[build] Created {PROJECT_NAME} ({pid})")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[build] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
