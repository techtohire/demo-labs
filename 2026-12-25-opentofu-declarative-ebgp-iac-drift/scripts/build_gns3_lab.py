#!/usr/bin/env python3
"""Recreate the OpenTofu v1.13.13 Declarative eBGP IaC & Drift Remediation lab in GNS3."""
import json
import os
import sys
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-opentofu-declarative-ebgp-iac-drift"


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode()
        return json.loads(body) if body else {}


def find_template(name_substr):
    templates = api("GET", "/templates")
    for t in templates:
        if t["name"].lower() == name_substr.lower():
            return t
    for t in templates:
        if name_substr.lower() in t["name"].lower():
            return t
    raise RuntimeError(f"GNS3 template not found: {name_substr}")


def main():
    existing = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if existing:
        proj = existing[0]
        print(f"Using existing project {proj['name']} ({proj['project_id']})")
        api("POST", f"/projects/{proj['project_id']}/open")
    else:
        proj = api("POST", "/projects", {"name": PROJECT_NAME})
        print(f"Created project {proj['name']} ({proj['project_id']})")
    pid = proj["project_id"]

    frr_tpl = find_template("FRR - LabForge")
    sw_tpl = find_template("Ethernet switch")
    nat_tpl = find_template("NAT")

    node_specs = [
        ("IaC-OpenTofu", frr_tpl["template_id"], -360, 0),
        ("Mgmt-Switch", sw_tpl["template_id"], -60, 0),
        ("FRR-Router-A", frr_tpl["template_id"], 260, -140),
        ("FRR-Router-B", frr_tpl["template_id"], 260, 140),
        ("OOB-NAT", nat_tpl["template_id"], -360, -220),
    ]

    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    for name, tid, x, y in node_specs:
        if name not in nodes:
            n = api("POST", f"/projects/{pid}/templates/{tid}", {"compute_id": "local", "x": x, "y": y})
            n = api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", {"name": name, "x": x, "y": y})
            nodes[name] = n
            print(f"Added node {name} ({n['node_id']})")

    # Links:
    # Mgmt plane (10.30.10.0/24): IaC-OpenTofu:eth0, FRR-Router-A:eth0, FRR-Router-B:eth0 <-> Mgmt-Switch
    # Data plane eBGP transit (192.168.30.0/30): FRR-Router-A:eth1 <-> FRR-Router-B:eth1
    # Bootstrap OOB: IaC-OpenTofu:eth1 <-> OOB-NAT
    desired_links = [
        ("IaC-OpenTofu", 0, 0, "Mgmt-Switch", 0, 0),
        ("Mgmt-Switch", 0, 1, "FRR-Router-A", 0, 0),
        ("Mgmt-Switch", 0, 2, "FRR-Router-B", 0, 0),
        ("FRR-Router-A", 1, 0, "FRR-Router-B", 1, 0),
        ("IaC-OpenTofu", 1, 0, "OOB-NAT", 0, 0),
    ]

    existing_links = api("GET", f"/projects/{pid}/links")
    existing_pairs = set()
    for lk in existing_links:
        ns = lk["nodes"]
        existing_pairs.add(frozenset([
            (ns[0]["node_id"], ns[0]["adapter_number"], ns[0]["port_number"]),
            (ns[1]["node_id"], ns[1]["adapter_number"], ns[1]["port_number"]),
        ]))

    for n1, a1, p1, n2, a2, p2 in desired_links:
        pair = frozenset([(nodes[n1]["node_id"], a1, p1), (nodes[n2]["node_id"], a2, p2)])
        if pair not in existing_pairs:
            api(
                "POST",
                f"/projects/{pid}/links",
                {
                    "nodes": [
                        {"node_id": nodes[n1]["node_id"], "adapter_number": a1, "port_number": p1},
                        {"node_id": nodes[n2]["node_id"], "adapter_number": a2, "port_number": p2},
                    ]
                },
            )
            print(f"Wired {n1} ({a1}/{p1}) <-> {n2} ({a2}/{p2})")

    api("POST", f"/projects/{pid}/nodes/start")
    print(f"All nodes started in project {PROJECT_NAME} ({pid})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
