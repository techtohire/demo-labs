#!/usr/bin/env python3
"""Recreate the 6-node Read-Only MCP Network Diagnostics Agent GNS3 topology."""
import json, os, urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-ai-mcp-readonly-netops")

def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=data,
                                 headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}

def main():
    ts = {t["name"]: t["template_id"] for t in api("GET", "/templates")}
    iosv_tid = next(v for k, v in ts.items() if "iosv 15.9" in k.lower())
    ceos_tid = next(v for k, v in ts.items() if "ceos" in k.lower())
    host_tid = ts.get("AG-Zeek-Lab-Host") or next(v for k, v in ts.items() if "frr" in k.lower())
    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]
    def add(tid, name, x, y):
        return api("POST", f"/projects/{pid}/templates/{tid}", {"name": name, "x": x, "y": y})
    n = {
        "Host-A":            add(host_tid, "Host-A", -420, 60),
        "Core-IOSv":         add(iosv_tid, "Core-IOSv", -160, 60),
        "Edge-cEOS":         add(ceos_tid, "Edge-cEOS", 160, 60),
        "Host-B":            add(host_tid, "Host-B", 420, 60),
        "Mgmt-Switch":       api("POST", f"/projects/{pid}/nodes", {"name": "Mgmt-Switch", "node_type": "ethernet_switch", "compute_id": "local", "x": 0, "y": -140}),
        "AI-MCP-Controller": add(host_tid, "AI-MCP-Controller", 0, -310),
    }
    def wire(a, ap, b, bp):
        api("POST", f"/projects/{pid}/links", {"nodes": [
            {"node_id": n[a]["node_id"], "adapter_number": ap[0], "port_number": ap[1]},
            {"node_id": n[b]["node_id"], "adapter_number": bp[0], "port_number": bp[1]},
        ]})
    wire("Host-A", (0, 0), "Core-IOSv", (2, 0))
    wire("Core-IOSv", (1, 0), "Edge-cEOS", (1, 0))
    wire("Edge-cEOS", (2, 0), "Host-B", (0, 0))
    wire("Core-IOSv", (0, 0), "Mgmt-Switch", (0, 0))
    wire("Edge-cEOS", (4, 0), "Mgmt-Switch", (0, 1))
    wire("AI-MCP-Controller", (0, 0), "Mgmt-Switch", (0, 2))
    print(f"Created GNS3 project {PROJECT_NAME} ({pid}) with 6 nodes.")

if __name__ == "__main__":
    main()
