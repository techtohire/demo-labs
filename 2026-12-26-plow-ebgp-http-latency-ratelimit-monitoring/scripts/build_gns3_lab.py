#!/usr/bin/env python3
"""Build the 5-node Plow Multi-AS FRR eBGP HTTP Latency & Rate-Limit Monitoring GNS3 lab."""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-plow-ebgp-http-latency-ratelimit-monitoring")
FRR_TEMPLATE = os.environ.get("GNS3_FRR_TEMPLATE", "FRR - LabForge")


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
    templates = api("GET", "/v2/templates")
    tpl_map = {t["name"]: t["template_id"] for t in templates}
    if FRR_TEMPLATE not in tpl_map:
        sys.exit(f"ERROR: Template '{FRR_TEMPLATE}' not found.")
    frr_tid = tpl_map[FRR_TEMPLATE]

    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if proj is None:
        proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
        print(f"Created project {PROJECT_NAME}: {proj['project_id']}")
    else:
        api("POST", f"/v2/projects/{proj['project_id']}/open", {})
    pid = proj["project_id"]

    existing = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    layout = [
        ("Plow-Monitor", -440, -60),
        ("Edge-FRR-AS65421", -140, -60),
        ("Core-FRR-AS65422", 180, -60),
        ("API-Origin", 460, -60),
        ("WAN-Attacker", -140, 200),
    ]
    nodes = {}
    for name, x, y in layout:
        if name in existing:
            nodes[name] = existing[name]
        else:
            nodes[name] = api("POST", f"/v2/projects/{pid}/templates/{frr_tid}", {"x": x, "y": y, "name": name})
            print(f"Added node {name}: {nodes[name]['node_id']}")

    existing_links = api("GET", f"/v2/projects/{pid}/links")
    linked = {tuple(sorted((ep["node_id"], ep["adapter_number"]) for ep in lk["nodes"])) for lk in existing_links}
    wiring = [
        ("Plow-Monitor", 0, "Edge-FRR-AS65421", 0),       # 10.142.10.0/24 (Monitor LAN)
        ("Edge-FRR-AS65421", 1, "Core-FRR-AS65422", 0),   # 172.16.142.0/30 (eBGP Transit)
        ("Core-FRR-AS65422", 1, "API-Origin", 0),         # 10.142.20.0/24 (API Origin Zone)
        ("Edge-FRR-AS65421", 2, "WAN-Attacker", 0),       # 198.51.100.0/24 (Untrusted WAN)
    ]
    for a_n, a_ad, b_n, b_ad in wiring:
        key = tuple(sorted([(nodes[a_n]["node_id"], a_ad), (nodes[b_n]["node_id"], b_ad)]))
        if key not in linked:
            api(
                "POST",
                f"/v2/projects/{pid}/links",
                {
                    "nodes": [
                        {"node_id": nodes[a_n]["node_id"], "adapter_number": a_ad, "port_number": 0},
                        {"node_id": nodes[b_n]["node_id"], "adapter_number": b_ad, "port_number": 0},
                    ]
                },
            )
            print(f"Wired {a_n}:eth{a_ad} <-> {b_n}:eth{b_ad}")

    api("POST", f"/v2/projects/{pid}/nodes/start", {})
    print(f"Started all 5 nodes in {PROJECT_NAME} ({pid})")


if __name__ == "__main__":
    main()
