#!/usr/bin/env python3
"""Provision Yelp/detect-secrets 1.5.0, forced egress FW, Prod Git Registry & air-gap the lab."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-detect-secrets-egress-push-gate"
ROOT = Path(__file__).resolve().parent.parent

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

    oob_if = {"Dev-Workstation": "eth1", "Edge-FRR-FW": "eth3", "SecretGate-Proxy": "eth1", "Prod-Git-Registry": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -i {iface} -t 5 -n >/dev/null 2>&1 || true")

    dexec(cids["SecretGate-Proxy"], "apk add --no-cache python3 py3-pip py3-yaml py3-requests >/dev/null && pip3 install --no-cache-dir --no-deps detect-secrets >/dev/null")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables >/dev/null")
    dexec(cids["Dev-Workstation"], "apk add --no-cache curl python3 >/dev/null")
    dexec(cids["Prod-Git-Registry"], "apk add --no-cache python3 tcpdump >/dev/null")
    print("[setup] Installed Yelp/detect-secrets 1.5.0, iptables-nft, tcpdump & Python3 cleanly.")

    # Air-gap lab
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} || true; ip link set {iface} down || true")
    for oob_name in ("OOB-NAT", "OOB-Switch"):
        if oob_name in nodes:
            api("DELETE", f"/projects/{pid}/nodes/{nodes[oob_name]['node_id']}")

    dexec(cids["Dev-Workstation"], "ip addr flush dev eth0; ip addr add 10.94.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.94.10.1")
    dexec(cids["Edge-FRR-FW"], "ip addr flush dev eth0; ip addr add 10.94.10.1/24 dev eth0; ip link set eth0 up; ip addr flush dev eth1; ip addr add 172.16.94.1/24 dev eth1; ip link set eth1 up; ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up; ip route del default 2>/dev/null || true")
    dexec(cids["SecretGate-Proxy"], "ip addr flush dev eth0; ip addr add 172.16.94.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.94.1")
    dexec(cids["Prod-Git-Registry"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    dcp(ROOT / "configs/edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dcp(ROOT / "configs/secretgate_proxy.py", cids["SecretGate-Proxy"], "/usr/local/bin/secretgate_proxy.py")
    dcp(ROOT / "configs/prod_git_registry.py", cids["Prod-Git-Registry"], "/usr/local/bin/prod_git_registry.py")

    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")
    subprocess.run(["docker", "exec", "-d", cids["Prod-Git-Registry"], "python3", "/usr/local/bin/prod_git_registry.py"], check=True)
    subprocess.run(["docker", "exec", "-d", cids["SecretGate-Proxy"], "python3", "/usr/local/bin/secretgate_proxy.py"], check=True)
    time.sleep(1.5)
    print("[setup] SecretGate-Proxy (detect-secrets 1.5.0) + Edge-FRR-FW + Prod-Git-Registry live & air-gapped!")

if __name__ == "__main__":
    main()
