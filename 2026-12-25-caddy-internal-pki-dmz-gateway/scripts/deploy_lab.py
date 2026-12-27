#!/usr/bin/env python3
"""
Installs Caddy v2.11.9 on Caddy-GW, initializes tls internal Enterprise PKI automatically,
starts App-Blue & App-Green backends, distributes Caddy's auto-minted Local Root CA to
WAN-Client, and shuts down all temporary OOB-NAT links cleanly.
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-caddy-internal-pki-dmz-gateway")
CADDY_VER = os.environ.get("CADDY_VERSION", "2.11.9")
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

    edge, gw, wan = nodes["Edge-FRR"], nodes["Caddy-GW"], nodes["WAN-Client"]
    blue, green = nodes["App-Blue"], nodes["App-Green"]

    # 1. Edge-FRR 3-zone routing
    dexec(edge, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "edge-frr.conf").read_bytes())
    api("POST", f"/projects/{pid}/nodes/{edge['node_id']}/stop", {})
    time.sleep(1.5)
    api("POST", f"/projects/{pid}/nodes/{edge['node_id']}/start", {})
    time.sleep(3)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    edge = nodes["Edge-FRR"]
    dexec(edge, "sysctl -w net.ipv4.ip_forward=1 >/dev/null")

    # 2. Deploy App-Blue & App-Green
    for bnode, ip, label in ((blue, "172.16.210.11/24", "App-Blue"), (green, "172.16.210.12/24", "App-Green")):
        dexec(bnode, "cat > /opt/app_backend.py", input_bytes=(CONFIGS / "app_backend.py").read_bytes())
        dexec(bnode, f"ip addr flush dev eth0 || true && ip link set eth0 up && ip addr add {ip} dev eth0 && ip route replace default via 172.16.210.1 && killall python3 2>/dev/null || true")
        dexec(bnode, f"python3 /opt/app_backend.py {label} >/dev/null 2>&1", detach=True)

    # 3. Install Caddy v2.11.9 on Caddy-GW, start tls internal PKI, disconnect OOB eth1
    print(f"[INFO] Installing Caddy v{CADDY_VER} on Caddy-GW ...", flush=True)
    dexec(gw, f"""
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl tar ca-certificates tcpdump
        mkdir -p /etc/caddy /var/log/caddy /tmp/caddy-inst
        if [ ! -x /usr/local/bin/caddy ]; then
            cd /tmp/caddy-inst
            curl -fsSL -o caddy.tgz "https://github.com/caddyserver/caddy/releases/download/v{CADDY_VER}/caddy_{CADDY_VER}_linux_amd64.tar.gz"
            tar -xzf caddy.tgz
            install -m 755 caddy /usr/local/bin/caddy
            rm -rf /tmp/caddy-inst
        fi
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.210.20.10/24 dev eth0
        ip route replace default via 10.210.20.1
    """)
    dexec(gw, "cat > /etc/caddy/Caddyfile.base", input_bytes=(CONFIGS / "Caddyfile.base").read_bytes())
    dexec(gw, "cat > /etc/caddy/Caddyfile.hardened", input_bytes=(CONFIGS / "Caddyfile.hardened").read_bytes())
    dexec(gw, "rm -f /var/log/caddy/access.jsonl && killall caddy 2>/dev/null || true", check=False)
    dexec(gw, "XDG_DATA_HOME=/data /usr/local/bin/caddy run --config /etc/caddy/Caddyfile.base --adapter caddyfile >/var/log/caddy/caddy.log 2>&1", detach=True)

    # Wait for Caddy auto-minted Local Root CA cert
    root_crt = b""
    for _ in range(25):
        out = dexec(gw, "cat /data/caddy/pki/authorities/local/root.crt 2>/dev/null || true", check=False)
        if "BEGIN CERTIFICATE" in out:
            root_crt = out.encode()
            break
        time.sleep(1.5)
    if not root_crt:
        raise RuntimeError("Caddy internal PKI root.crt not generated!")

    # 4. Install curl on WAN-Client, trust Caddy Local CA, map gw.corp.internal, shut down OOB eth1
    dexec(wan, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 198.51.100.10/24 dev eth0
        ip route replace default via 198.51.100.1
        grep -q 'gw.corp.internal' /etc/hosts || echo '10.210.20.10 gw.corp.internal' >> /etc/hosts
        mkdir -p /etc/caddy-pki
    """)
    dexec(wan, "cat > /etc/caddy-pki/caddy-root.crt", input_bytes=root_crt)
    cver = dexec(gw, "/usr/local/bin/caddy version").strip()
    print(f"[OK] Caddy {cver} & automatic tls internal PKI ready! Run scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
