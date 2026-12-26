#!/usr/bin/env python3
"""Build the Scapy Packet-Level Firewall Policy & uRPF Audit GNS3 lab.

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
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-scapy-firewall-policy-audit")


def api(method: str, path: str, payload=None):
    url = f"{GNS3_SERVER}{path}"
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method=method,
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
    parser = argparse.ArgumentParser(description="Build Scapy Firewall Policy Audit GNS3 Lab")
    parser.add_argument("--no-start", action="store_true", help="Create topology without starting nodes")
    parser.add_argument("--project-name", default=PROJECT_NAME, help="GNS3 project name")
    args = parser.parse_args()

    version = api("GET", "/v2/version")
    print(f"[+] Connected to GNS3 {version.get('version')} at {GNS3_SERVER}")

    templates = api("GET", "/v2/templates")
    frr_tpl = find_template(templates, "FRR - LabForge")
    sw_tpl  = find_template(templates, "Ethernet switch")
    nat_tpl = find_template(templates, "NAT")

    existing = [p for p in api("GET", "/v2/projects") if p["name"] == args.project_name]
    if existing:
        project = existing[0]
        print(f"[!] Reusing existing project {args.project_name!r} ({project['project_id']})")
        if project.get("status") != "opened":
            api("POST", f"/v2/projects/{project['project_id']}/open", {})
    else:
        project = api("POST", "/v2/projects", {"name": args.project_name})
        print(f"[+] Created project {project['name']} ({project['project_id']})")

    pid = project["project_id"]

    node_specs = [
        ("Scapy-Auditor", frr_tpl["template_id"], -360,    0),
        ("Perimeter-FW",  frr_tpl["template_id"],  -60,    0),
        ("DMZ-App",       frr_tpl["template_id"],  -60,  220),
        ("Corp-R1",       frr_tpl["template_id"],  200,    0),
        ("Corp-DB",       frr_tpl["template_id"],  420,    0),
        ("OOB-SW",        sw_tpl["template_id"],  -210, -180),
        ("OOB-NAT",       nat_tpl["template_id"], -210, -320),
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
            if node.get("name") != name:
                node = api("PUT", f"/v2/projects/{pid}/nodes/{node['node_id']}", {"name": name})
            nodes[name] = node
            print(f"[+] Added node {name} ({node['node_id']})")

    link_specs = [
        ("Scapy-Auditor", 0, 0, "Perimeter-FW", 0, 0),  # 198.51.100.0/24 WAN Untrusted
        ("Perimeter-FW",  1, 0, "DMZ-App",      0, 0),  # 172.16.30.0/24 DMZ
        ("Perimeter-FW",  2, 0, "Corp-R1",      0, 0),  # 10.255.30.0/30 OSPF Transit
        ("Corp-R1",       1, 0, "Corp-DB",      0, 0),  # 10.30.40.0/24 Corp Protected
        # Shared OOB NAT for package installs only (isolated from data-plane OSPF)
        ("OOB-NAT",       0, 0, "OOB-SW",       0, 0),
        ("Scapy-Auditor", 1, 0, "OOB-SW",       0, 1),
        ("Perimeter-FW",  3, 0, "OOB-SW",       0, 2),
    ]

    existing_links = api("GET", f"/v2/projects/{pid}/links")
    existing_pairs = {
        tuple(sorted((n["node_id"], n["adapter_number"], n["port_number"]) for n in l["nodes"]))
        for l in existing_links
    }

    for a_name, a_adp, a_port, b_name, b_adp, b_port in link_specs:
        a_id, b_id = nodes[a_name]["node_id"], nodes[b_name]["node_id"]
        pair = tuple(sorted([(a_id, a_adp, a_port), (b_id, b_adp, b_port)]))
        if pair in existing_pairs:
            print(f"[=] Link exists: {a_name}({a_adp}/{a_port}) <-> {b_name}({b_adp}/{b_port})")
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
        print(f"[+] Wired {a_name}({a_adp}/{a_port}) <-> {b_name}({b_adp}/{b_port})")

    if not args.no_start:
        print("[+] Starting all nodes...")
        api("POST", f"/v2/projects/{pid}/nodes/start", {})
        time.sleep(3)
        for n in api("GET", f"/v2/projects/{pid}/nodes"):
            print(f"    - {n['name']:15s} | status={n['status']:8s} | console={n.get('console')}")

    print(f"\n[OK] Project ready: {args.project_name} ({pid})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
