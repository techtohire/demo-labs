#!/usr/bin/env python3
"""Build the 4-node mr-karan/doggo v1.5.0 DNS & DoH Network Monitoring lab in GNS3."""
import json, os, urllib.request

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-doggo-dns-dot-doh-network-monitoring"

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3}/v2{path}", data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}

def main():
    for p in api("GET", "/projects"):
        if p["name"] == PROJECT_NAME:
            pid = p["project_id"]
            for act in ("nodes/stop", "close"):
                try:
                    api("POST", f"/projects/{pid}/{act}")
                except Exception:
                    pass
            api("DELETE", f"/projects/{pid}")

    tmps = {t["name"]: t["template_id"] for t in api("GET", "/templates")}
    proj = api("POST", "/projects", {"name": PROJECT_NAME})
    pid = proj["project_id"]

    def add_node(tid, name, x, y, adapters=None):
        n = api("POST", f"/projects/{pid}/templates/{tid}", {"x": x, "y": y, "compute_id": "local"})
        upd = {"name": name}
        if adapters is not None:
            upd["properties"] = {"adapters": adapters}
        api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", upd)
        return n["node_id"]

    probe = add_node(tmps["FRR - LabForge"], "NetMon-Doggo-Probe", -360,   0, adapters=2)
    fw    = add_node(tmps["FRR - LabForge"], "Edge-FRR-FW",         -20,   0, adapters=4)
    dns   = add_node(tmps["FRR - LabForge"], "Core-DNS-Server",     320, -90, adapters=2)
    wan   = add_node(tmps["FRR - LabForge"], "WAN-Spoofer",         -20, 200, adapters=2)

    oob_sw  = add_node(tmps["Ethernet switch"], "OOB-Switch",   0, -260)
    oob_nat = add_node(tmps["NAT"],             "OOB-NAT",    220, -260)

    def link(a, aa, ap, b, ba, bp):
        api("POST", f"/projects/{pid}/links", {"nodes": [
            {"node_id": a, "adapter_number": aa, "port_number": ap},
            {"node_id": b, "adapter_number": ba, "port_number": bp},
        ]})

    link(probe, 0, 0, fw,  0, 0)
    link(fw,    1, 0, dns, 0, 0)
    link(wan,   0, 0, fw,  2, 0)

    link(oob_nat, 0, 0, oob_sw, 0, 0)
    link(probe, 1, 0, oob_sw, 0, 1)
    link(fw,    3, 0, oob_sw, 0, 2)
    link(dns,   1, 0, oob_sw, 0, 3)
    link(wan,   1, 0, oob_sw, 0, 4)

    print(f"Created GNS3 project {PROJECT_NAME} ({pid}) with 4 lab nodes + OOB bootstrap.")

if __name__ == "__main__":
    main()
