#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Recreates the 5-node 3-zone Scrapli eBGP Automation GNS3 lab."""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-scrapli-async-multirouter-bgp-audit")


def api(method: str, path: str, payload: dict | None = None):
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


def main():
    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    frr_tid = templates["FRR - LabForge"]
    sw_tid = templates["Ethernet switch"]
    nat_tid = templates["NAT"]

    for p in api("GET", "/v2/projects"):
        if p["name"] == PROJECT_NAME:
            pid = p["project_id"]
            try:
                api("POST", f"/v2/projects/{pid}/nodes/stop")
            except Exception:
                pass
            try:
                api("POST", f"/v2/projects/{pid}/close")
            except Exception:
                pass
            api("DELETE", f"/v2/projects/{pid}")

    proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]

    def add_node(tid, name, x, y, adapters=None):
        n = api("POST", f"/v2/projects/{pid}/templates/{tid}", {"x": x, "y": y, "compute_id": "local"})
        upd = {"name": name}
        if adapters is not None:
            upd["properties"] = {"adapters": adapters}
        api("PUT", f"/v2/projects/{pid}/nodes/{n['node_id']}", upd)
        return n["node_id"]

    ctrl = add_node(frr_tid, "Scrapli-Controller", -420, -120, adapters=2)
    corp = add_node(frr_tid, "Corp-User", -420, 140, adapters=2)
    fw = add_node(frr_tid, "Mgmt-FRR-FW", -120, 0, adapters=4)
    mgmt_sw = add_node(sw_tid, "Mgmt-Switch", 120, 0)
    r1 = add_node(frr_tid, "Core-R1", 360, -130, adapters=3)
    r2 = add_node(frr_tid, "Core-R2", 360, 130, adapters=3)

    oob_sw = add_node(sw_tid, "OOB-Switch", -120, 290)
    oob_nat = add_node(nat_tid, "OOB-NAT", -120, 420)

    def link(n1, a1, p1, n2, a2, p2):
        api("POST", f"/v2/projects/{pid}/links", {
            "nodes": [
                {"node_id": n1, "adapter_number": a1, "port_number": p1},
                {"node_id": n2, "adapter_number": a2, "port_number": p2},
            ]
        })

    # Management & Security Zones
    link(ctrl, 0, 0, fw, 0, 0)      # 10.84.10.0/24
    link(fw, 1, 0, mgmt_sw, 0, 0)   # 172.16.84.0/24
    link(r1, 0, 0, mgmt_sw, 0, 1)
    link(r2, 0, 0, mgmt_sw, 0, 2)
    link(corp, 0, 0, fw, 2, 0)      # 10.84.30.0/24

    # Live eBGP Transit Link Core-R1 <-> Core-R2 (10.84.100.0/30)
    link(r1, 1, 0, r2, 1, 0)

    # Temporary OOB bootstrap
    link(ctrl, 1, 0, oob_sw, 0, 0)
    link(fw, 3, 0, oob_sw, 0, 1)
    link(r1, 2, 0, oob_sw, 0, 2)
    link(r2, 2, 0, oob_sw, 0, 3)
    link(corp, 1, 0, oob_sw, 0, 4)
    link(oob_nat, 0, 0, oob_sw, 0, 5)

    print(f"Created GNS3 project {PROJECT_NAME} ({pid}) with 5 routers/hosts + Mgmt-Switch + OOB bootstrap.")


if __name__ == "__main__":
    main()
