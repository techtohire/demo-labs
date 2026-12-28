#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Recreates the 5-node 4-zone Blocky DNS Firewall GNS3 topology."""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-blocky-dns-firewall-client-groups")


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

    corp = add_node(frr_tid, "Corp-Client", -360, -140, adapters=2)
    guest = add_node(frr_tid, "Guest-Untrusted", -360, 140, adapters=2)
    fw = add_node(frr_tid, "Edge-FRR-FW", -40, 0, adapters=5)
    blocky = add_node(frr_tid, "Blocky-DNS-FW", 260, -140, adapters=2)
    upstream = add_node(frr_tid, "Upstream-DNS", 260, 140, adapters=2)

    oob_sw = add_node(sw_tid, "OOB-Switch", -40, 280)
    oob_nat = add_node(nat_tid, "OOB-NAT", -40, 410)

    def link(n1, a1, p1, n2, a2, p2):
        api("POST", f"/v2/projects/{pid}/links", {
            "nodes": [
                {"node_id": n1, "adapter_number": a1, "port_number": p1},
                {"node_id": n2, "adapter_number": a2, "port_number": p2},
            ]
        })

    # Data plane 4 routed zones
    link(corp, 0, 0, fw, 0, 0)       # 10.83.10.0/24
    link(blocky, 0, 0, fw, 1, 0)     # 172.16.83.0/24
    link(upstream, 0, 0, fw, 2, 0)   # 10.83.20.0/24
    link(guest, 0, 0, fw, 3, 0)      # 10.83.30.0/24

    # Temporary OOB bootstrap switch -> NAT (removed after air-gapping in setup_lab.py)
    link(corp, 1, 0, oob_sw, 0, 0)
    link(fw, 4, 0, oob_sw, 0, 1)
    link(blocky, 1, 0, oob_sw, 0, 2)
    link(upstream, 1, 0, oob_sw, 0, 3)
    link(guest, 1, 0, oob_sw, 0, 4)
    link(oob_nat, 0, 0, oob_sw, 0, 5)

    print(f"Created GNS3 project {PROJECT_NAME} ({pid}) with 5 lab nodes + OOB bootstrap.")


if __name__ == "__main__":
    main()
