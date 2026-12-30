#!/usr/bin/env python3
"""Provision hadolint v2.17.0, forced egress FW, Prod Build Registry & air-gap."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-hadolint-dockerfile-supply-chain-gate"
ROOT = Path(__file__).resolve().parent.parent
HADO_URL = "https://github.com/hadolint/hadolint/releases/download/v2.17.0/hadolint-linux-x86_64"

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3}/v2{path}", data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}

def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=True, capture_output=True, text=True).stdout

def dcp(src, cid, dst):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)

def main():
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    api("POST", f"/projects/{pid}/open")
    api("POST", f"/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    cids = {k: v["properties"]["container_id"] for k, v in nodes.items() if "container_id" in v.get("properties", {})}
    print("[setup] Started nodes:", {k: v[:12] for k, v in cids.items()})

    oob_if = {"Dev-Builder": "eth1", "Edge-FRR-FW": "eth3", "Hadolint-Gate": "eth1", "Prod-Build-Registry": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -i {iface} -t 5 -n >/dev/null 2>&1 || true")

    dexec(cids["Hadolint-Gate"], f"apk add --no-cache curl python3 >/dev/null && curl -fsSL {HADO_URL} -o /usr/local/bin/hadolint && chmod +x /usr/local/bin/hadolint")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables >/dev/null")
    dexec(cids["Dev-Builder"], "apk add --no-cache curl python3 >/dev/null")
    dexec(cids["Prod-Build-Registry"], "apk add --no-cache python3 tcpdump >/dev/null")
    print("[setup] Installed hadolint v2.17.0, iptables-nft, tcpdump & Python3 cleanly.")

    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} || true; ip link set {iface} down || true")
    for oob_name in ("OOB-NAT", "OOB-Switch"):
        if oob_name in nodes:
            api("DELETE", f"/projects/{pid}/nodes/{nodes[oob_name]['node_id']}")

    dexec(cids["Dev-Builder"], "ip addr flush dev eth0; ip addr add 10.99.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.99.10.1")
    dexec(cids["Edge-FRR-FW"], "ip addr flush dev eth0; ip addr add 10.99.10.1/24 dev eth0; ip link set eth0 up; ip addr flush dev eth1; ip addr add 172.16.99.1/24 dev eth1; ip link set eth1 up; ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up; ip route del default 2>/dev/null || true")
    dexec(cids["Hadolint-Gate"], "ip addr flush dev eth0; ip addr add 172.16.99.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.99.1")
    dexec(cids["Prod-Build-Registry"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(ROOT / "configs/edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dcp(ROOT / "configs/hadolint_gate.py", cids["Hadolint-Gate"], "/usr/local/bin/hadolint_gate.py")
    dcp(ROOT / "configs/prod_registry.py", cids["Prod-Build-Registry"], "/usr/local/bin/prod_registry.py")

    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")
    subprocess.run(["docker", "exec", "-d", cids["Prod-Build-Registry"], "python3", "/usr/local/bin/prod_registry.py"], check=True)
    subprocess.run(["docker", "exec", "-d", cids["Hadolint-Gate"], "python3", "/usr/local/bin/hadolint_gate.py"], check=True)
    time.sleep(1.5)
    print("[setup] Hadolint-Gate (v2.17.0) + Edge-FRR-FW + Prod-Build-Registry live & air-gapped!")

if __name__ == "__main__":
    main()
