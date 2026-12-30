#!/usr/bin/env python3
"""Provision IPs, Fairwinds Polaris v10.2.9 binary, firewall rules, and tear down OOB NAT."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-polaris-k8s-network-security-audit-gate"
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

    for name, oob_if in [("Platform-Deployer", "eth1"), ("Edge-FRR-FW", "eth3"), ("Polaris-Audit-Gate", "eth1"), ("Prod-K8s-Cluster", "eth1")]:
        dexec(cids[name], f"ip link set {oob_if} up && udhcpc -i {oob_if} -q -n >/dev/null 2>&1 || true")

    dexec(cids["Platform-Deployer"], "apk add --no-cache curl python3 >/dev/null")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables >/dev/null")
    dexec(cids["Prod-K8s-Cluster"], "apk add --no-cache curl python3 tcpdump >/dev/null")
    dexec(cids["Polaris-Audit-Gate"], (
        "apk add --no-cache curl python3 tar >/dev/null && "
        "curl -fsSL https://github.com/FairwindsOps/polaris/releases/download/v10.2.9/polaris_10.2.9_linux_amd64.tar.gz | tar -xz -C /usr/local/bin polaris && "
        "chmod +x /usr/local/bin/polaris && polaris version"
    ))

    for name, oob_if in [("Platform-Deployer", "eth1"), ("Edge-FRR-FW", "eth3"), ("Polaris-Audit-Gate", "eth1"), ("Prod-K8s-Cluster", "eth1")]:
        dexec(cids[name], f"ip addr flush dev {oob_if} && ip link set {oob_if} down && ip route del default 2>/dev/null || true")
    for n in api("GET", f"/projects/{pid}/nodes"):
        if n["node_type"] in ("nat", "ethernet_switch"):
            api("DELETE", f"/projects/{pid}/nodes/{n['node_id']}")

    dexec(cids["Platform-Deployer"], "ip addr flush dev eth0; ip addr add 10.103.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.103.10.1")
    dexec(cids["Edge-FRR-FW"], (
        "ip addr flush dev eth0; ip addr add 10.103.10.1/24 dev eth0; ip link set eth0 up; "
        "ip addr flush dev eth1; ip addr add 172.16.103.1/24 dev eth1; ip link set eth1 up; "
        "ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up"
    ))
    dexec(cids["Polaris-Audit-Gate"], "ip addr flush dev eth0; ip addr add 172.16.103.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.103.1")
    dexec(cids["Prod-K8s-Cluster"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(ROOT / "configs/edge-fw-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-fw-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-fw-iptables.sh && /usr/local/bin/edge-fw-iptables.sh")

    dcp(ROOT / "configs/polaris_gate.py", cids["Polaris-Audit-Gate"], "/usr/local/bin/polaris_gate.py")
    dcp(ROOT / "configs/prod_k8s_receiver.py", cids["Prod-K8s-Cluster"], "/usr/local/bin/prod_k8s_receiver.py")

    subprocess.run(["docker", "exec", "-d", cids["Prod-K8s-Cluster"], "python3", "/usr/local/bin/prod_k8s_receiver.py"], check=True)
    subprocess.run(["docker", "exec", "-d", cids["Polaris-Audit-Gate"], "python3", "/usr/local/bin/polaris_gate.py"], check=True)
    time.sleep(1.5)
    print("[setup] Provisioning complete — Fairwinds Polaris v10.2.9 audit gate live on 172.16.103.10:8080")

if __name__ == "__main__":
    main()
