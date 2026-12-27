#!/usr/bin/env python3
"""Create the NVIDIA SkillSpector AI Skill Supply-Chain Inspection Gate GNS3 topology via REST API."""
import json
import os
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-skillspector-ai-skill-supplychain-firewall-gate")


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def main():
    projects = api("GET", "/v2/projects")
    existing = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if existing:
        pid = existing["project_id"]
        if existing.get("status") != "opened":
            api("POST", f"/v2/projects/{pid}/open", {})
        print(f"Reusing open project {PROJECT_NAME} ({pid})")
    else:
        proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"Created project {PROJECT_NAME} ({pid})")

    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    for req_t in ["FRR - LabForge", "BIRD - LabForge"]:
        if req_t not in templates:
            sys.exit(f"Missing required GNS3 template: {req_t}")

    nodes_spec = [
        ("AI-Agent-Workstation", "FRR - LabForge", -360, -60, 1),
        ("Edge-FRR-FW", "FRR - LabForge", -60, -60, 4),
        ("SkillSpector-Gate", "BIRD - LabForge", 240, -60, 1),
        ("Skill-Registry-Origin", "FRR - LabForge", 520, -60, 1),
        ("WAN-Attacker", "FRR - LabForge", -60, 180, 1),
    ]

    existing_nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    node_ids = {}
    for name, tmpl, x, y, adapters in nodes_spec:
        if name in existing_nodes:
            nid = existing_nodes[name]["node_id"]
        else:
            n = api("POST", f"/v2/projects/{pid}/templates/{templates[tmpl]}", {"x": x, "y": y, "name": name})
            nid = n["node_id"]
            if adapters > 1:
                api("PUT", f"/v2/projects/{pid}/nodes/{nid}", {"properties": {"adapters": adapters}})
        node_ids[name] = nid
        print(f"Node ready: {name} ({nid})")

    # Pre-seed /etc/network/interfaces on BIRD - LabForge so bird gets a router ID at boot
    ifcfg = (
        "auto lo\niface lo inet loopback\n\n"
        "auto eth0\niface eth0 inet static\n"
        "  address 10.149.30.10\n  netmask 255.255.255.0\n  gateway 10.149.30.1\n"
    ).encode("utf-8")
    urllib.request.urlopen(
        urllib.request.Request(
            f"{GNS3_SERVER}/v2/projects/{pid}/nodes/{node_ids['SkillSpector-Gate']}/files/etc/network/interfaces",
            data=ifcfg,
            method="POST",
        ),
        timeout=30,
    ).read()

    links_spec = [
        ("AI-Agent-Workstation", 0, "Edge-FRR-FW", 0),
        ("Edge-FRR-FW", 1, "SkillSpector-Gate", 0),
        ("Edge-FRR-FW", 2, "Skill-Registry-Origin", 0),
        ("Edge-FRR-FW", 3, "WAN-Attacker", 0),
    ]
    existing_links = api("GET", f"/v2/projects/{pid}/links")
    existing_pairs = {frozenset((ep["node_id"], ep["adapter_number"]) for ep in lk["nodes"]) for lk in existing_links}
    for n1, a1, n2, a2 in links_spec:
        key = frozenset([(node_ids[n1], a1), (node_ids[n2], a2)])
        if key not in existing_pairs:
            api("POST", f"/v2/projects/{pid}/links", {
                "nodes": [
                    {"node_id": node_ids[n1], "adapter_number": a1, "port_number": 0},
                    {"node_id": node_ids[n2], "adapter_number": a2, "port_number": 0},
                ]
            })
            print(f"Wired {n1}:eth{a1} <-> {n2}:eth{a2}")

    api("POST", f"/v2/projects/{pid}/nodes/start", {})
    time.sleep(3.0)
    print(f"All {len(node_ids)} nodes started in {PROJECT_NAME}.")


if __name__ == "__main__":
    main()
