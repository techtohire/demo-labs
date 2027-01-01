#!/usr/bin/env python3
"""Recreate the 6-node MikroTik CHR 7.25.1 Dual-WAN OSPF ECMP & Native BFD lab via GNS3 REST API."""
import json
import os
import urllib.request

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")


def api(method: str, path: str, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"}, method=method
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def find_template(templates, *needles):
    for n in needles:
        for t in templates:
            if n.lower() in t["name"].lower():
                return t
    raise RuntimeError(f"Template not found for {needles}")


def build_lab(project_name: str = "ag-demo-mikrotik-ospf-bfd"):
    templates = api("GET", "/templates")
    t_mt = find_template(templates, "MikroTik CHR 7.25.1", "MikroTik CHR")
    t_host = find_template(templates, "AG-BIND9-DNSSEC-Node")

    for p in api("GET", "/projects"):
        if p["name"] == project_name:
            api("POST", f"/projects/{p['project_id']}/close")
            api("DELETE", f"/projects/{p['project_id']}")

    proj = api("POST", "/projects", {"name": project_name})
    pid = proj["project_id"]

    nodes = {}
    layout = [
        ("Branch-PC", t_host["template_id"], -520, 0),
        ("MT-Branch-R1", t_mt["template_id"], -260, 0),
        ("ISP-Primary", t_host["template_id"], 0, -160),
        ("ISP-Backup", t_host["template_id"], 0, 160),
        ("MT-HQ-R2", t_mt["template_id"], 260, 0),
        ("HQ-App", t_host["template_id"], 520, 0),
    ]
    for name, tid, x, y in layout:
        nd = api("POST", f"/projects/{pid}/templates/{tid}", {"x": x, "y": y})
        api("PUT", f"/projects/{pid}/nodes/{nd['node_id']}", {"name": name})
        nodes[name] = nd["node_id"]

    def link(n1, a1, p1, n2, a2, p2):
        api("POST", f"/projects/{pid}/links", {
            "nodes": [
                {"node_id": nodes[n1], "adapter_number": a1, "port_number": p1},
                {"node_id": nodes[n2], "adapter_number": a2, "port_number": p2},
            ]
        })

    # ether1=adapter0, ether2=adapter1, ether3=adapter2 on MikroTik CHR
    # AG-BIND9-DNSSEC-Node has 2 adapters (eth0=0, eth1=1) -> perfect for transparent L2 WAN bridges!
    link("Branch-PC", 0, 0, "MT-Branch-R1", 2, 0)
    link("MT-Branch-R1", 0, 0, "ISP-Primary", 0, 0)
    link("ISP-Primary", 1, 0, "MT-HQ-R2", 0, 0)
    link("MT-Branch-R1", 1, 0, "ISP-Backup", 0, 0)
    link("ISP-Backup", 1, 0, "MT-HQ-R2", 1, 0)
    link("MT-HQ-R2", 2, 0, "HQ-App", 0, 0)

    print(f"Created GNS3 project {project_name} ({pid}) with {len(nodes)} nodes.")
    return pid, nodes


if __name__ == "__main__":
    build_lab()
