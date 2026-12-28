#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Rebuilds the 3-Zone ISC Kea DHCPv4 & Control-Agent REST API Automation Lab."""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-kea-dhcp4-rest-api-subnet-automation")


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

    ctrl = add_node(pid, t_frr, "NetAuto-Controller", -400, -100, adapters=2)
    guest = add_node(pid, t_frr, "Guest-Untrusted", -400, 120, adapters=2)
    fw = add_node(pid, t_frr, "Edge-FRR-FW", -40, 0, adapters=4)
    acc_sw = add_node(pid, t_sw, "Access-Switch", 220, 0)
    kea = add_node(pid, t_frr, "Kea-DHCP-Server", 460, -140, adapters=2)
    cli_dyn = add_node(pid, t_frr, "DHCP-Client-Dyn", 460, 0, adapters=2)
    cli_res = add_node(pid, t_frr, "DHCP-Client-Static", 460, 140, adapters=2)
    oob_sw = add_node(pid, t_sw, "OOB-Switch", -40, 260)
    oob_nat = add_node(pid, t_nat, "OOB-NAT", -40, 390)

    # Routed + L2 Access links
    link(pid, ctrl, 0, 0, fw, 0, 0)         # 10.54.10.0/24 (NetAuto)
    link(pid, guest, 0, 0, fw, 2, 0)        # 10.54.30.0/24 (Untrusted Guest)
    link(pid, fw, 1, 0, acc_sw, 0, 0)       # 172.16.54.0/24 (Access VLAN 54)
    link(pid, kea, 0, 0, acc_sw, 0, 1)
    link(pid, cli_dyn, 0, 0, acc_sw, 0, 2)
    link(pid, cli_res, 0, 0, acc_sw, 0, 3)

    # Temporary OOB provisioning links (shut down before verification!)
    link(pid, ctrl, 1, 0, oob_sw, 0, 0)
    link(pid, guest, 1, 0, oob_sw, 0, 1)
    link(pid, fw, 3, 0, oob_sw, 0, 2)
    link(pid, kea, 1, 0, oob_sw, 0, 3)
    link(pid, cli_dyn, 1, 0, oob_sw, 0, 4)
    link(pid, cli_res, 1, 0, oob_sw, 0, 5)
    link(pid, oob_sw, 0, 6, oob_nat, 0, 0)

    print("[build] Wired 3 routed zones + L2 Access-Switch for live DHCPv4 DORA & Kea REST API!")


if __name__ == "__main__":
    main()
