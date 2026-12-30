#!/usr/bin/env python3
"""Provision Kyverno CLI v1.20.0, ClusterPolicy YAML, forced FW, Prod Cluster API & air-gap."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-kyverno-policy-as-code-admission-gate"
ROOT = Path(__file__).resolve().parent.parent
KYV_URL = "https://github.com/kyverno/kyverno/releases/download/v1.20.0/kyverno-cli_v1.20.0_linux_x86_64.tar.gz"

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

    oob_if = {"GitOps-Client": "eth1", "Edge-FRR-FW": "eth3", "Kyverno-Policy-Gate": "eth1", "Prod-Cluster-API": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -i {iface} -t 5 -n >/dev/null 2>&1 || true")

    dexec(cids["Kyverno-Policy-Gate"], f"apk add --no-cache curl python3 >/dev/null && curl -fsSL {KYV_URL} | tar -xz -C /usr/local/bin kyverno && chmod +x /usr/local/bin/kyverno")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables >/dev/null")
    dexec(cids["GitOps-Client"], "apk add --no-cache curl python3 >/dev/null")
    dexec(cids["Prod-Cluster-API"], "apk add --no-cache python3 tcpdump >/dev/null")
    print("[setup] Installed Kyverno CLI v1.20.0, iptables-nft, tcpdump & Python3 cleanly.")

    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} || true; ip link set {iface} down || true")
    for oob_name in ("OOB-NAT", "OOB-Switch"):
        if oob_name in nodes:
            api("DELETE", f"/projects/{pid}/nodes/{nodes[oob_name]['node_id']}")

    dexec(cids["GitOps-Client"], "ip addr flush dev eth0; ip addr add 10.101.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.101.10.1")
    dexec(cids["Edge-FRR-FW"], "ip addr flush dev eth0; ip addr add 10.101.10.1/24 dev eth0; ip link set eth0 up; ip addr flush dev eth1; ip addr add 172.16.101.1/24 dev eth1; ip link set eth1 up; ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up; ip route del default 2>/dev/null || true")
    dexec(cids["Kyverno-Policy-Gate"], "ip addr flush dev eth0; ip addr add 172.16.101.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.101.1")
    dexec(cids["Prod-Cluster-API"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(ROOT / "configs/edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dcp(ROOT / "configs/kyverno-policies.yaml", cids["Kyverno-Policy-Gate"], "/etc/kyverno-policies.yaml")
    dcp(ROOT / "configs/kyverno_gate.py", cids["Kyverno-Policy-Gate"], "/usr/local/bin/kyverno_gate.py")
    dcp(ROOT / "configs/prod_cluster_api.py", cids["Prod-Cluster-API"], "/usr/local/bin/prod_cluster_api.py")

    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")
    subprocess.run(["docker", "exec", "-d", cids["Prod-Cluster-API"], "python3", "/usr/local/bin/prod_cluster_api.py"], check=True)
    subprocess.run(["docker", "exec", "-d", cids["Kyverno-Policy-Gate"], "python3", "/usr/local/bin/kyverno_gate.py"], check=True)
    time.sleep(1.5)
    print("[setup] Kyverno CLI v1.20.0 Policy-as-Code Gate + Edge-FRR-FW + Prod-Cluster-API live!")

if __name__ == "__main__":
    main()
