#!/usr/bin/env python3
"""Build the Suricata Routed IDS/IPS GNS3 lab from scratch using the GNS3 REST API.

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-suricata-routed-ids-ips")


def api(method: str, path: str, payload=None):
    url = f"{GNS3_SERVER}{path}"
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
            return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {body}") from exc


def find_template(templates, name: str):
    for t in templates:
        if t.get("name") == name:
            return t
    raise RuntimeError(f"GNS3 template not found: {name!r}")


def main():
    parser = argparse.ArgumentParser(description="Build Suricata Routed IDS/IPS GNS3 lab")
    parser.add_argument("--no-start", action="store_true", help="Create topology without starting nodes")
    parser.add_argument("--project-name", default=PROJECT_NAME, help="GNS3 project name")
    args = parser.parse_args()

    version = api("GET", "/v2/version")
    print(f"[+] Connected to GNS3 {version.get('version')} at {GNS3_SERVER}")

    templates = api("GET", "/v2/templates")
    frr_tpl = find_template(templates, "FRR - LabForge")
    nat_tpl = find_template(templates, "NAT")

    existing = [p for p in api("GET", "/v2/projects") if p["name"] == args.project_name]
    if existing:
        project = existing[0]
        print(f"[!] Project {args.project_name!r} already exists ({project['project_id']}); opening it.")
        if project.get("status") != "opened":
            api("POST", f"/v2/projects/{project['project_id']}/open", {})
    else:
        project = api("POST", "/v2/projects", {"name": args.project_name})
        print(f"[+] Created project {project['name']} ({project['project_id']})")

    pid = project["project_id"]

    node_specs = [
        ("WAN-Client", frr_tpl["template_id"], -420, 0),
        ("Edge-R1",    frr_tpl["template_id"], -220, 0),
        ("IDS-FW",     frr_tpl["template_id"],    0, 0),
        ("Core-R2",    frr_tpl["template_id"],  220, 0),
        ("Corp-App",   frr_tpl["template_id"],  420, 0),
        ("DMZ-Web",    frr_tpl["template_id"],    0, 200),
        ("OOB-NAT",    nat_tpl["template_id"],    0, -200),
    ]

    existing_nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    nodes = {}
    for name, tpl_id, x, y in node_specs:
        if name in existing_nodes:
            nodes[name] = existing_nodes[name]
            print(f"[=] Reusing node {name}")
        else:
            node = api(
                "POST",
                f"/v2/projects/{pid}/templates/{tpl_id}",
                {"name": name, "x": x, "y": y, "compute_id": "local"},
            )
            # Ensure exact node name
            if node.get("name") != name:
                node = api("PUT", f"/v2/projects/{pid}/nodes/{node['node_id']}", {"name": name})
            nodes[name] = node
            print(f"[+] Added node {name} ({node['node_id']})")

    link_specs = [
        ("WAN-Client", 0, 0, "Edge-R1",  0, 0),  # 198.51.100.0/24
        ("Edge-R1",    1, 0, "IDS-FW",   0, 0),  # 10.255.1.0/30
        ("IDS-FW",     1, 0, "Core-R2",  0, 0),  # 10.255.2.0/30
        ("Core-R2",    1, 0, "Corp-App", 0, 0),  # 10.10.20.0/24
        ("IDS-FW",     2, 0, "DMZ-Web",  0, 0),  # 172.16.10.0/24
        ("IDS-FW",     3, 0, "OOB-NAT",  0, 0),  # OOB NAT for package install
    ]

    existing_links = api("GET", f"/v2/projects/{pid}/links")
    existing_pairs = set()
    for l in existing_links:
        ends = tuple(sorted((n["node_id"], n["adapter_number"], n["port_number"]) for n in l["nodes"]))
        existing_pairs.add(ends)

    for a_name, a_adp, a_port, b_name, b_adp, b_port in link_specs:
        a_id, b_id = nodes[a_name]["node_id"], nodes[b_name]["node_id"]
        pair = tuple(sorted([(a_id, a_adp, a_port), (b_id, b_adp, b_port)]))
        if pair in existing_pairs:
            print(f"[=] Link exists: {a_name}:eth{a_adp} <-> {b_name}:eth{b_adp}")
            continue
        api(
            "POST",
            f"/v2/projects/{pid}/links",
            {
                "nodes": [
                    {"node_id": a_id, "adapter_number": a_adp, "port_number": a_port},
                    {"node_id": b_id, "adapter_number": b_adp, "port_number": b_port},
                ]
            },
        )
        print(f"[+] Wired {a_name}:eth{a_adp} <-> {b_name}:eth{b_adp}")

    if not args.no_start:
        print("[+] Starting all nodes...")
        api("POST", f"/v2/projects/{pid}/nodes/start", {})
        time.sleep(3)
        refreshed = api("GET", f"/v2/projects/{pid}/nodes")
        for n in refreshed:
            print(f"    - {n['name']:12s} | status={n['status']:8s} | console={n.get('console')}")

    print(f"\n[OK] Project ready: {args.project_name} ({pid})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
