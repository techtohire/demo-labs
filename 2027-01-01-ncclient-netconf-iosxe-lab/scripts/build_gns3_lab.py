#!/usr/bin/env python3
"""Build and boot the live GNS3 lab for 2027-01-01-ncclient-netconf-iosxe-lab."""
import json
import time
import urllib.request
from pathlib import Path

GNS3 = "http://127.0.0.1:3080/v2"
PROJECT_NAME = "ag-demo-ncclient-netconf-iosxe-2027"
OUT_DIR = Path("/home/superuser/downloads/anti-gravity-demos/2027-01-01-ncclient-netconf-iosxe-lab")

TPL_CAT8000V = "50d0f9c3-b7ad-4951-9bca-30cb365bc272"
TPL_AUTOHOST = "28a4ed4e-72cd-4fbb-a524-5480100530f6"
TPL_SWITCH   = "1966b864-93e7-32d5-965f-001384eec461"
TPL_NAT      = "df8f4ea9-33b7-3e96-86a2-c39bc9bb649c"


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def main():
    (OUT_DIR / "gns3").mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    proj = next((p for p in projs if p["name"] == PROJECT_NAME), None)
    if proj:
        pid = proj["project_id"]
        if proj["status"] != "opened":
            api("POST", f"/projects/{pid}/open", {})
        print(f"Opened existing project {PROJECT_NAME} ({pid})")
    else:
        proj = api("POST", "/projects", {"name": PROJECT_NAME})
        pid = proj["project_id"]
        print(f"Created project {PROJECT_NAME} ({pid})")

    nodes = api("GET", f"/projects/{pid}/nodes")
    by_name = {n["name"]: n for n in nodes}

    def ensure_node(name, tpl_id, x, y):
        if name in by_name:
            return by_name[name]
        n = api("POST", f"/projects/{pid}/templates/{tpl_id}", {"x": x, "y": y, "compute_id": "local"})
        n = api("PUT", f"/projects/{pid}/nodes/{n['node_id']}", {"name": name})
        by_name[name] = n
        print(f"  Added node {name} ({n['node_id']}) console={n.get('console')}")
        return n

    rtr = ensure_node("IOSXE-RTR01", TPL_CAT8000V, 240, -60)
    sw  = ensure_node("Mgmt-Switch", TPL_SWITCH, 0, -60)
    hst = ensure_node("Auto-Host",   TPL_AUTOHOST, -240, -60)
    nat = ensure_node("NAT-Cloud",   TPL_NAT, -240, 140)

    links = api("GET", f"/projects/{pid}/links")
    existing_pairs = set()
    for lk in links:
        ns = lk["nodes"]
        existing_pairs.add(frozenset([(ns[0]["node_id"], ns[0]["adapter_number"], ns[0]["port_number"]),
                                      (ns[1]["node_id"], ns[1]["adapter_number"], ns[1]["port_number"])]))

    def ensure_link(n1, a1, p1, n2, a2, p2):
        key = frozenset([(n1["node_id"], a1, p1), (n2["node_id"], a2, p2)])
        if key in existing_pairs:
            return
        api("POST", f"/projects/{pid}/links", {
            "nodes": [
                {"node_id": n1["node_id"], "adapter_number": a1, "port_number": p1},
                {"node_id": n2["node_id"], "adapter_number": a2, "port_number": p2},
            ]
        })
        existing_pairs.add(key)
        print(f"  Linked {n1['name']}[{a1}/{p1}] <-> {n2['name']}[{a2}/{p2}]")

    ensure_link(rtr, 0, 0, sw, 0, 0)   # Gi1 <-> Mgmt-Switch port 0
    ensure_link(hst, 0, 0, sw, 0, 1)   # eth0 <-> Mgmt-Switch port 1
    ensure_link(hst, 1, 0, nat, 0, 0)  # eth1 <-> NAT cloud

    # Start all nodes
    api("POST", f"/projects/{pid}/nodes/start", {})
    time.sleep(2)
    nodes = api("GET", f"/projects/{pid}/nodes")
    topo = {
        "project_id": pid,
        "project_name": PROJECT_NAME,
        "nodes": {
            n["name"]: {
                "node_id": n["node_id"],
                "node_type": n["node_type"],
                "console": n.get("console"),
                "console_type": n.get("console_type"),
                "status": n.get("status"),
            }
            for n in nodes
        },
    }
    (OUT_DIR / "gns3" / "topology.json").write_text(json.dumps(topo, indent=2) + "\n")
    print(json.dumps(topo, indent=2))


if __name__ == "__main__":
    main()
