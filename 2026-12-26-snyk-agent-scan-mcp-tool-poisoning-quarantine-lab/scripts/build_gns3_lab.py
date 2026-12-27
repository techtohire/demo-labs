#!/usr/bin/env python3
"""Build the 6-node snyk/agent-scan v0.7.5 MCP Tool-Poisoning & Quarantine GNS3 lab."""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-snyk-agent-scan-mcp-tool-poisoning-quarantine-lab"
)
FRR_TEMPLATE = os.environ.get("FRR_TEMPLATE_NAME", "FRR - LabForge")
BIRD_TEMPLATE = os.environ.get("BIRD_TEMPLATE_NAME", "BIRD - LabForge")


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def main():
    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    for tname in (FRR_TEMPLATE, BIRD_TEMPLATE):
        if tname not in templates:
            sys.exit(f"ERROR: GNS3 template '{tname}' not found on {GNS3_SERVER}")

    projects = api("GET", "/v2/projects")
    existing = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if existing:
        pid = existing["project_id"]
        if existing.get("status") != "opened":
            api("POST", f"/v2/projects/{pid}/open")
        print(f"Reusing existing project {PROJECT_NAME} ({pid})")
    else:
        proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"Created project {PROJECT_NAME} ({pid})")

    current_nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}

    docker_nodes = [
        ("AI-SecOps-Scanner", BIRD_TEMPLATE, -380, 0),
        ("Edge-Firewall", FRR_TEMPLATE, -60, 0),
        ("Clean-MCP-Server", FRR_TEMPLATE, 380, -140),
        ("Poisoned-MCP-Server", FRR_TEMPLATE, 380, 140),
        ("Local-Analysis-Engine", FRR_TEMPLATE, -60, -230),
    ]
    for name, tname, x, y in docker_nodes:
        if name not in current_nodes:
            node = api(
                "POST",
                f"/v2/projects/{pid}/templates/{templates[tname]}",
                {"name": name, "x": x, "y": y},
            )
            if tname == BIRD_TEMPLATE:
                iface = (
                    "auto eth0\n"
                    "iface eth0 inet static\n"
                    "\taddress 10.168.10.10\n"
                    "\tnetmask 255.255.255.0\n"
                    "\tgateway 10.168.10.1\n"
                ).encode()
                urllib.request.urlopen(
                    urllib.request.Request(
                        f"{GNS3_SERVER}/v2/projects/{pid}/nodes/{node['node_id']}/files/etc/network/interfaces",
                        data=iface,
                        method="POST",
                    ),
                    timeout=30,
                ).read()
            current_nodes[name] = node
            print(f"  + Added {name} ({tname})")

    if "DMZ-MCP-Switch" not in current_nodes:
        sw = api(
            "POST",
            f"/v2/projects/{pid}/nodes",
            {
                "name": "DMZ-MCP-Switch",
                "node_type": "ethernet_switch",
                "compute_id": "local",
                "x": 160,
                "y": 0,
            },
        )
        current_nodes["DMZ-MCP-Switch"] = sw
        print("  + Added DMZ-MCP-Switch (ethernet_switch)")

    links = [
        ("AI-SecOps-Scanner", 0, 0, "Edge-Firewall", 0, 0),
        ("Edge-Firewall", 1, 0, "DMZ-MCP-Switch", 0, 0),
        ("Clean-MCP-Server", 0, 0, "DMZ-MCP-Switch", 0, 1),
        ("Poisoned-MCP-Server", 0, 0, "DMZ-MCP-Switch", 0, 2),
        ("Local-Analysis-Engine", 0, 0, "Edge-Firewall", 2, 0),
    ]
    existing_pairs = {
        tuple(sorted((ep["node_id"], ep["adapter_number"], ep["port_number"]) for ep in lnk["nodes"]))
        for lnk in api("GET", f"/v2/projects/{pid}/links")
    }
    for a_n, a_a, a_p, b_n, b_a, b_p in links:
        a_id, b_id = current_nodes[a_n]["node_id"], current_nodes[b_n]["node_id"]
        pair = tuple(sorted(((a_id, a_a, a_p), (b_id, b_a, b_p))))
        if pair not in existing_pairs:
            api(
                "POST",
                f"/v2/projects/{pid}/links",
                {
                    "nodes": [
                        {"node_id": a_id, "adapter_number": a_a, "port_number": a_p},
                        {"node_id": b_id, "adapter_number": b_a, "port_number": b_p},
                    ]
                },
            )
            print(f"  + Wired {a_n} <-> {b_n}")

    api("POST", f"/v2/projects/{pid}/nodes/start")
    print("All 6 nodes started successfully.")


if __name__ == "__main__":
    main()
