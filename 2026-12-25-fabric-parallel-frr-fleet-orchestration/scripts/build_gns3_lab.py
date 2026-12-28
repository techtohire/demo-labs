#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Rebuilds the 5-Node Fabric Parallel Multi-Router FRR Fleet Orchestration Lab."""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-fabric-parallel-frr-fleet-orchestration")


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


def find_template(templates: list[dict], name: str) -> str:
    for t in templates:
        if t["name"] == name:
            return t["template_id"]
    raise RuntimeError(f"GNS3 template not found: {name}")


def add_node(pid: str, tid: str, name: str, x: int, y: int, adapters: int | None = None) -> dict:
    node = api("POST", f"/v2/projects/{pid}/templates/{tid}", {"x": x, "y": y, "compute_id": "local"})
    upd = {"name": name}
    if adapters is not None:
        upd["properties"] = {"adapters": adapters}
    return api("PUT", f"/v2/projects/{pid}/nodes/{node['node_id']}", upd)


def link(pid: str, n1: dict, a1: int, p1: int, n2: dict, a2: int, p2: int):
    api(
        "POST",
        f"/v2/projects/{pid}/links",
        {
            "nodes": [
                {"node_id": n1["node_id"], "adapter_number": a1, "port_number": p1},
                {"node_id": n2["node_id"], "adapter_number": a2, "port_number": p2},
            ]
        },
    )


def main():
    existing = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        api("POST", f"/v2/projects/{pid}/open")
        print(f"[build] Reusing existing project {PROJECT_NAME} ({pid})")
        return

    templates = api("GET", "/v2/templates")
    t_frr = find_template(templates, "FRR - LabForge")
    t_sw = find_template(templates, "Ethernet switch")
    t_nat = find_template(templates, "NAT")

    proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    print(f"[build] Created {PROJECT_NAME} ({pid})")

    ctrl = add_node(pid, t_frr, "NetAuto-Fabric", -400, 0, adapters=2)
    fw = add_node(pid, t_frr, "Mgmt-FRR-FW", -80, 0, adapters=4)
    core_sw = add_node(pid, t_sw, "Core-Mgmt-Switch", 180, -120)
    r1 = add_node(pid, t_frr, "Core-FRR-R1", 420, -210, adapters=2)
    r2 = add_node(pid, t_frr, "Core-FRR-R2", 420, -30, adapters=2)
    user = add_node(pid, t_frr, "Corp-User", 260, 170, adapters=2)
    oob_sw = add_node(pid, t_sw, "OOB-Switch", -80, 290)
    oob_nat = add_node(pid, t_nat, "OOB-NAT", -80, 410)

    link(pid, ctrl, 0, 0, fw, 0, 0)         # 10.67.10.0/24 (Fabric Controller)
    link(pid, fw, 1, 0, core_sw, 0, 0)      # 172.16.67.0/24 (Core Router Fleet LAN)
    link(pid, core_sw, 0, 1, r1, 0, 0)      # Core-FRR-R1 (.11)
    link(pid, core_sw, 0, 2, r2, 0, 0)      # Core-FRR-R2 (.12)
    link(pid, fw, 2, 0, user, 0, 0)         # 10.67.30.0/24 (Corp User)

    link(pid, ctrl, 1, 0, oob_sw, 0, 0)
    link(pid, fw, 3, 0, oob_sw, 0, 1)
    link(pid, r1, 1, 0, oob_sw, 0, 2)
    link(pid, r2, 1, 0, oob_sw, 0, 3)
    link(pid, user, 1, 0, oob_sw, 0, 4)
    link(pid, oob_sw, 0, 5, oob_nat, 0, 0)

    print("[build] Wired 5-node multi-router fleet across 3 zones cleanly!")


if __name__ == "__main__":
    main()
