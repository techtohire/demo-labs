#!/usr/bin/env python3
"""scripts/build_gns3_lab.py — Rebuilds the 5-node 4-Zone Prometheus SNMP Exporter SecOps Lab (Demo #76)."""
import json
import os
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-snmp-exporter-secops-router-telemetry")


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

    scraper = add_node(pid, t_frr, "SecOps-Scraper", -380, -80, adapters=2)
    fw = add_node(pid, t_frr, "Mgmt-FRR-FW", 0, 0, adapters=5)
    exporter = add_node(pid, t_frr, "SNMP-Exporter-Hub", 380, -170, adapters=2)
    router = add_node(pid, t_frr, "Core-FRR-Router", 380, 0, adapters=2)
    wan = add_node(pid, t_frr, "WAN-Spoofer", 380, 170, adapters=2)
    oob_sw = add_node(pid, t_sw, "OOB-Switch", -180, 260)
    oob_nat = add_node(pid, t_nat, "OOB-NAT", -380, 260)

    link(pid, scraper, 0, 0, fw, 0, 0)    # 10.78.10.0/24 (SecOps Scraper)
    link(pid, fw, 1, 0, exporter, 0, 0)   # 172.16.78.0/24 (SNMP Exporter Hub :9116)
    link(pid, fw, 2, 0, router, 0, 0)     # 10.78.20.0/24 (Core FRR Router UDP/161)
    link(pid, fw, 3, 0, wan, 0, 0)        # 10.78.30.0/24 (Untrusted WAN Spoofer)

    link(pid, scraper, 1, 0, oob_sw, 0, 0)
    link(pid, fw, 4, 0, oob_sw, 0, 1)
    link(pid, exporter, 1, 0, oob_sw, 0, 2)
    link(pid, router, 1, 0, oob_sw, 0, 3)
    link(pid, wan, 1, 0, oob_sw, 0, 4)
    link(pid, oob_sw, 0, 5, oob_nat, 0, 0)

    print("[build] Wired 4 routed zones + temporary OOB links cleanly!")


if __name__ == "__main__":
    main()
