#!/usr/bin/env python3
"""Create the 5-node cloudflare/gortr v0.15.0 RPKI-to-Router & FRR BGP Hijack Defense GNS3 lab."""
import json
import os
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-gortr-rpki-bgp-origin-validation-hijack-defense-lab")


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


def post_raw(path: str, text: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", data=text.encode("utf-8"), method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def main():
    templates = {t["name"]: t["template_id"] for t in api("GET", "/v2/templates")}
    for req_t in ("FRR - LabForge", "BIRD - LabForge"):
        if req_t not in templates:
            sys.exit(f"Required GNS3 template '{req_t}' not found.")

    existing = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if existing:
        pid = existing[0]["project_id"]
        api("POST", f"/v2/projects/{pid}/open", {})
        print(f"Opened existing project {PROJECT_NAME} ({pid})")
    else:
        proj = api("POST", "/v2/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"Created project {PROJECT_NAME} ({pid})")

    nodes_spec = [
        ("GoRTR-RPKI-Cache", "BIRD - LabForge", -380, -120),
        ("Corp-Client", "FRR - LabForge", -380, 140),
        ("Edge-FRR-AS65601", "FRR - LabForge", 0, 0),
        ("Legit-Peer-AS65602", "FRR - LabForge", 380, -120),
        ("Hijacker-AS65666", "FRR - LabForge", 380, 140),
    ]
    existing_nodes = {n["name"]: n["node_id"] for n in api("GET", f"/v2/projects/{pid}/nodes")}
    node_ids = {}
    for name, tmpl, x, y in nodes_spec:
        if name in existing_nodes:
            nid = existing_nodes[name]
        else:
            n = api("POST", f"/v2/projects/{pid}/templates/{templates[tmpl]}", {"x": x, "y": y, "name": name})
            nid = n["node_id"]
            if n["name"] != name:
                api("PUT", f"/v2/projects/{pid}/nodes/{nid}", {"name": name})
        node_ids[name] = nid
        print(f"Node ready: {name} ({nid})")

    post_raw(
        f"/v2/projects/{pid}/nodes/{node_ids['GoRTR-RPKI-Cache']}/files/etc/network/interfaces",
        "auto eth0\niface eth0 inet static\n\taddress 10.163.30.10\n\tnetmask 255.255.255.0\n\tgateway 10.163.30.1\n",
    )

    links_spec = [
        ("Edge-FRR-AS65601", 0, "GoRTR-RPKI-Cache", 0),
        ("Edge-FRR-AS65601", 1, "Legit-Peer-AS65602", 0),
        ("Edge-FRR-AS65601", 2, "Hijacker-AS65666", 0),
        ("Edge-FRR-AS65601", 3, "Corp-Client", 0),
    ]
    cur_links = api("GET", f"/v2/projects/{pid}/links")
    wired = {frozenset((ep["node_id"], ep["adapter_number"]) for ep in lk["nodes"]) for lk in cur_links}
    for a, pa, b, pb in links_spec:
        key = frozenset({(node_ids[a], pa), (node_ids[b], pb)})
        if key not in wired:
            api("POST", f"/v2/projects/{pid}/links", {
                "nodes": [
                    {"node_id": node_ids[a], "adapter_number": pa, "port_number": 0},
                    {"node_id": node_ids[b], "adapter_number": pb, "port_number": 0},
                ]
            })
            print(f"Wired {a}:eth{pa} <-> {b}:eth{pb}")

    api("POST", f"/v2/projects/{pid}/nodes/start", {})
    time.sleep(4.0)
    print(f"All 5 nodes started in {PROJECT_NAME}.")


if __name__ == "__main__":
    main()
