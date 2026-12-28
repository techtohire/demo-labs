#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Rebuilds the 4-Router FRRouting OSPF MD5 Auth, BFD Failover & Prefix-List Filtering Lab in GNS3."""
import json
import os
import sys
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-frr-ospf-md5-bfd-prefix-filter")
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
        if len(nodes) >= 6:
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
        "R1-Branch": add_node(tpl_frr, "R1-Branch", -340, 0, adapters=3),
        "R2-Core-Primary": add_node(tpl_frr, "R2-Core-Primary", 0, -150, adapters=3),
        "R3-Core-Backup": add_node(tpl_frr, "R3-Core-Backup", 0, 150, adapters=3),
        "R4-DC-Edge": add_node(tpl_frr, "R4-DC-Edge", 340, 0, adapters=3),
        "OOB-Switch": add_node(tpl_sw, "OOB-Switch", 0, 320),
        "OOB-NAT": add_node(tpl_nat, "OOB-NAT", 240, 320),
    }

    def link(a, aa, ap, b, ba, bp):
        api("POST", f"/v2/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[a]["node_id"], "adapter_number": aa, "port_number": ap},
                {"node_id": nodes[b]["node_id"], "adapter_number": ba, "port_number": bp},
            ]
        })

    # Diamond OSPF + BFD topology:
    # R1 eth0 <-> R2 eth0 (172.16.46.0/30)   | R1 eth1 <-> R3 eth0 (172.16.46.4/30)
    # R2 eth1 <-> R4 eth0 (172.16.46.8/30)   | R3 eth1 <-> R4 eth1 (172.16.46.12/30)
    link("R1-Branch", 0, 0, "R2-Core-Primary", 0, 0)
    link("R1-Branch", 1, 0, "R3-Core-Backup", 0, 0)
    link("R2-Core-Primary", 1, 0, "R4-DC-Edge", 0, 0)
    link("R3-Core-Backup", 1, 0, "R4-DC-Edge", 1, 0)

    # Temporary OOB link (eth2 on R1 for tcpdump install; shut DOWN before verification!)
    link("R1-Branch", 2, 0, "OOB-Switch", 0, 0)
    link("OOB-NAT", 0, 0, "OOB-Switch", 0, 1)

    out = {"project_id": pid, "project_name": PROJECT_NAME, "nodes": {k: v["node_id"] for k, v in nodes.items()}}
    (DEMO_DIR / "gns3" / "project_state.json").write_text(json.dumps(out, indent=2))
    print(f"[build] Created {PROJECT_NAME} ({pid})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[build] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
