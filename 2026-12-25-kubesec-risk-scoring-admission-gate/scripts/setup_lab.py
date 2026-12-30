#!/usr/bin/env python3
"""Provision IPs, ControlPlane Kubesec v2.15.0 binary, firewall rules, and tear down OOB NAT."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-kubesec-risk-scoring-admission-gate"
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

    for name, oob_if in [("DevSecOps-Client", "eth1"), ("Edge-FRR-FW", "eth3"), ("Kubesec-Risk-Gate", "eth1"), ("Prod-K8s-API", "eth1")]:
        dexec(cids[name], f"ip link set {oob_if} up && udhcpc -i {oob_if} -q -n >/dev/null 2>&1 || true")

    dexec(cids["DevSecOps-Client"], "apk add --no-cache curl python3 >/dev/null")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables >/dev/null")
    dexec(cids["Prod-K8s-API"], "apk add --no-cache curl python3 tcpdump >/dev/null")
    dexec(cids["Kubesec-Risk-Gate"], (
        "apk add --no-cache curl python3 tar >/dev/null && "
        "curl -fsSL https://github.com/controlplaneio/kubesec/releases/download/v2.15.0/kubesec_linux_amd64.tar.gz | tar -xz -C /usr/local/bin kubesec && "
        "chmod +x /usr/local/bin/kubesec && "
        "mkdir -p /etc/kubesec/schemas/master-standalone-strict && "
        "curl -fsSL https://raw.githubusercontent.com/yannh/kubernetes-json-schema/master/master-standalone-strict/pod-v1.json -o /etc/kubesec/schemas/master-standalone-strict/pod-v1.json && "
        "kubesec version"
    ))

    for name, oob_if in [("DevSecOps-Client", "eth1"), ("Edge-FRR-FW", "eth3"), ("Kubesec-Risk-Gate", "eth1"), ("Prod-K8s-API", "eth1")]:
        dexec(cids[name], f"ip addr flush dev {oob_if} && ip link set {oob_if} down && ip route del default 2>/dev/null || true")
    for n in api("GET", f"/projects/{pid}/nodes"):
        if n["node_type"] in ("nat", "ethernet_switch"):
            api("DELETE", f"/projects/{pid}/nodes/{n['node_id']}")

    dexec(cids["DevSecOps-Client"], "ip addr flush dev eth0; ip addr add 10.111.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.111.10.1")
    dexec(cids["Edge-FRR-FW"], (
        "ip addr flush dev eth0; ip addr add 10.111.10.1/24 dev eth0; ip link set eth0 up; "
        "ip addr flush dev eth1; ip addr add 172.16.111.1/24 dev eth1; ip link set eth1 up; "
        "ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up"
    ))
    dexec(cids["Kubesec-Risk-Gate"], "ip addr flush dev eth0; ip addr add 172.16.111.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.111.1")
    dexec(cids["Prod-K8s-API"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(ROOT / "configs/edge-fw-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-fw-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-fw-iptables.sh && /usr/local/bin/edge-fw-iptables.sh")

    dcp(ROOT / "configs/kubesec_gate.py", cids["Kubesec-Risk-Gate"], "/usr/local/bin/kubesec_gate.py")
    dcp(ROOT / "configs/prod_k8s_receiver.py", cids["Prod-K8s-API"], "/usr/local/bin/prod_k8s_receiver.py")

    subprocess.run(["docker", "exec", "-d", cids["Prod-K8s-API"], "python3", "/usr/local/bin/prod_k8s_receiver.py"], check=True)
    subprocess.run(["docker", "exec", "-d", cids["Kubesec-Risk-Gate"], "python3", "/usr/local/bin/kubesec_gate.py"], check=True)
    time.sleep(1.5)
    print("[setup] Provisioning complete — Kubesec v2.15.0 risk-scoring gate live on 172.16.111.10:8080")

if __name__ == "__main__":
    main()
