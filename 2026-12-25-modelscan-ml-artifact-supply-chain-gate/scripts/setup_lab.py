#!/usr/bin/env python3
"""Provision IPs, ProtectAI ModelScan v0.8.8, firewall rules, and tear down OOB NAT."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-modelscan-ml-artifact-supply-chain-gate"
ROOT = Path(__file__).resolve().parent.parent

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"} if data else {}, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else None

def dexec(cid, cmd):
    subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=True)

def dcp(src, cid, dst):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)

def main():
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    api("POST", f"/projects/{pid}/nodes/start", {})
    time.sleep(3.0)

    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    cids = {k: v["properties"]["container_id"] for k, v in nodes.items() if "container_id" in v.get("properties", {})}
    print("[setup] Started nodes:", {k: v[:12] for k, v in cids.items()})

    for name, oob_if in [("ML-DataScientist", "eth1"), ("Edge-FRR-FW", "eth3"), ("ModelScan-Gate", "eth1"), ("Prod-ML-Registry", "eth1")]:
        dexec(cids[name], f"ip link set {oob_if} up && udhcpc -i {oob_if} -q -n >/dev/null 2>&1 || true")

    dexec(cids["ML-DataScientist"], "apk add --no-cache curl python3 >/dev/null")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables >/dev/null")
    dexec(cids["Prod-ML-Registry"], "apk add --no-cache curl python3 tcpdump >/dev/null")
    dexec(cids["ModelScan-Gate"], (
        "apk add --no-cache curl python3 py3-pip py3-numpy >/dev/null && "
        "pip3 install --no-cache-dir --no-deps modelscan >/dev/null && "
        "pip3 install --no-cache-dir click pathspec rich tomlkit >/dev/null && "
        "python3 -c 'import modelscan; print(\"ModelScan\", modelscan.__version__)'"
    ))

    # Tear down OOB NAT completely so ModelScan runs 100% air-gapped
    for name, oob_if in [("ML-DataScientist", "eth1"), ("Edge-FRR-FW", "eth3"), ("ModelScan-Gate", "eth1"), ("Prod-ML-Registry", "eth1")]:
        dexec(cids[name], f"ip addr flush dev {oob_if} && ip link set {oob_if} down && ip route del default 2>/dev/null || true")
    for n in api("GET", f"/projects/{pid}/nodes"):
        if n["node_type"] in ("nat", "ethernet_switch"):
            api("DELETE", f"/projects/{pid}/nodes/{n['node_id']}")

    dexec(cids["ML-DataScientist"], "ip addr flush dev eth0; ip addr add 10.106.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.106.10.1")
    dexec(cids["Edge-FRR-FW"], (
        "ip addr flush dev eth0; ip addr add 10.106.10.1/24 dev eth0; ip link set eth0 up; "
        "ip addr flush dev eth1; ip addr add 172.16.106.1/24 dev eth1; ip link set eth1 up; "
        "ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up"
    ))
    dexec(cids["ModelScan-Gate"], "ip addr flush dev eth0; ip addr add 172.16.106.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.106.1")
    dexec(cids["Prod-ML-Registry"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(ROOT / "configs/edge-fw-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-fw-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-fw-iptables.sh && /usr/local/bin/edge-fw-iptables.sh")

    dcp(ROOT / "configs/modelscan_gate.py", cids["ModelScan-Gate"], "/usr/local/bin/modelscan_gate.py")
    dcp(ROOT / "configs/prod_ml_registry.py", cids["Prod-ML-Registry"], "/usr/local/bin/prod_ml_registry.py")

    subprocess.run(["docker", "exec", "-d", cids["Prod-ML-Registry"], "python3", "/usr/local/bin/prod_ml_registry.py"], check=True)
    subprocess.run(["docker", "exec", "-d", cids["ModelScan-Gate"], "python3", "/usr/local/bin/modelscan_gate.py"], check=True)
    time.sleep(1.5)
    print("[setup] Provisioning complete — ProtectAI ModelScan v0.8.8 air-gapped ML gate live on 172.16.106.10:8080")

if __name__ == "__main__":
    main()
