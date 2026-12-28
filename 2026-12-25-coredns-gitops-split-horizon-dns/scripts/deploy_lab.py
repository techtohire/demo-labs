#!/usr/bin/env python3
"""
Installs CoreDNS v1.15.0 on CoreDNS-Srv with split-horizon views, reload 2s & Prometheus :9153,
installs bind-tools (dig) on Internal-Host & External-Host, configures Core-FRR 3-zone routing,
and shuts down all temporary OOB-NAT links cleanly.
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-coredns-gitops-split-horizon-dns")
COREDNS_VER = os.environ.get("COREDNS_VERSION", "1.15.0")
ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, input=None if detach else input_bytes, capture_output=True)
    out = p.stdout.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{out}\n{p.stderr.decode(errors='ignore')}")
    return out


def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    dns, core, ihost, ehost = nodes["CoreDNS-Srv"], nodes["Core-FRR"], nodes["Internal-Host"], nodes["External-Host"]

    # 1. Core-FRR 3-zone routing
    dexec(core, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "core-frr.conf").read_bytes())
    api("POST", f"/projects/{pid}/nodes/{core['node_id']}/stop", {})
    time.sleep(1.5)
    api("POST", f"/projects/{pid}/nodes/{core['node_id']}/start", {})
    time.sleep(3)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    core = nodes["Core-FRR"]
    dexec(core, "sysctl -w net.ipv4.ip_forward=1 >/dev/null")

    # 2. Install CoreDNS v1.15.0 + curl + tcpdump on CoreDNS-Srv, shut down OOB eth1
    print(f"[INFO] Installing CoreDNS v{COREDNS_VER} on CoreDNS-Srv ...", flush=True)
    dexec(dns, f"""
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl tar ca-certificates tcpdump
        mkdir -p /etc/coredns/zones /tmp/cdns-inst
        if [ ! -x /usr/local/bin/coredns ]; then
            cd /tmp/cdns-inst
            curl -fsSL -o coredns.tgz "https://github.com/coredns/coredns/releases/download/v{COREDNS_VER}/coredns_{COREDNS_VER}_linux_amd64.tgz"
            tar -xzf coredns.tgz
            install -m 755 coredns /usr/local/bin/coredns
            rm -rf /tmp/cdns-inst
        fi
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.220.10.10/24 dev eth0
        ip route replace default via 10.220.10.1
    """)
    dexec(dns, "cat > /etc/coredns/Corefile", input_bytes=(CONFIGS / "Corefile").read_bytes())
    dexec(dns, "cat > /etc/coredns/zones/db.internal", input_bytes=(CONFIGS / "db.internal").read_bytes())
    dexec(dns, "cat > /etc/coredns/zones/db.external", input_bytes=(CONFIGS / "db.external").read_bytes())
    dexec(dns, "killall coredns 2>/dev/null || true", check=False)
    dexec(dns, "/usr/local/bin/coredns -conf /etc/coredns/Corefile >/var/log/coredns.log 2>&1", detach=True)

    # 3. Install bind-tools (dig) on Internal-Host & External-Host and disconnect OOB eth1
    for hnode, ip, gw in ((ihost, "172.16.220.10/24", "172.16.220.1"), (ehost, "198.51.100.10/24", "198.51.100.1")):
        dexec(hnode, f"""
            set -e
            ip route del default 2>/dev/null || true
            ip link set eth1 up
            udhcpc -i eth1 -n -q -t 8 || true
            apk add --no-cache bind-tools
            ip addr flush dev eth1 || true
            ip link set eth1 down || true
            ip addr flush dev eth0 || true
            ip link set eth0 up
            ip addr add {ip} dev eth0
            ip route replace default via {gw}
        """)

    time.sleep(2.0)
    cver = dexec(dns, "/usr/local/bin/coredns -version | head -n 1").strip()
    print(f"[OK] {cver} ready! Run scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
