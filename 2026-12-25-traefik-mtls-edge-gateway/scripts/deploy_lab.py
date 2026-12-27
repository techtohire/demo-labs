#!/usr/bin/env python3
"""
Deploys Traefik v3.8.3 on Traefik-GW, generates an Enterprise Internal CA + Gateway TLS cert +
Authorized Client mTLS cert + Rogue Self-Signed cert, distributes certs to WAN-Client & Admin-Jump,
starts Backend-API, and shuts down all OOB-NAT links cleanly.
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-traefik-mtls-edge-gateway")
TRAEFIK_VER = os.environ.get("TRAEFIK_VERSION", "3.8.3")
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


def get_project_nodes():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    return pid, {n["name"]: n for n in nodes}


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, input=None if detach else input_bytes, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{p.stderr.decode(errors='ignore')}")
    return p.stdout.decode(errors="ignore")


def main():
    pid, nodes = get_project_nodes()
    print(f"[INFO] Deploying Traefik v{TRAEFIK_VER} Zero-Trust mTLS Gateway lab ({pid})", flush=True)

    # 1. Configure Edge-FRR 3-zone routing
    edge = nodes["Edge-FRR"]
    dexec(edge, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "edge-frr.conf").read_bytes())
    api("POST", f"/projects/{pid}/nodes/{edge['node_id']}/stop", {})
    time.sleep(1.5)
    api("POST", f"/projects/{pid}/nodes/{edge['node_id']}/start", {})
    time.sleep(3)
    _, nodes = get_project_nodes()
    dexec(nodes["Edge-FRR"], "sysctl -w net.ipv4.ip_forward=1 >/dev/null")

    # 2. Configure Backend-API
    dexec(nodes["Backend-API"], "cat > /opt/backend_api.py", input_bytes=(CONFIGS / "backend_api.py").read_bytes())
    dexec(nodes["Backend-API"], "ip addr flush dev eth0 || true && ip link set eth0 up && ip addr add 172.16.170.10/24 dev eth0 && ip route replace default via 172.16.170.1 && killall python3 2>/dev/null || true")
    dexec(nodes["Backend-API"], "python3 /opt/backend_api.py >/dev/null 2>&1", detach=True)

    # 3. Install Traefik v3.8.3 + openssl + tcpdump on Traefik-GW & mint full Enterprise PKI
    print(f"[INFO] Installing Traefik v{TRAEFIK_VER} & minting Enterprise CA + mTLS certs on Traefik-GW ...", flush=True)
    gw = nodes["Traefik-GW"]
    dexec(gw, f"""
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl ca-certificates tar openssl tcpdump
        mkdir -p /etc/traefik/certs /var/log/traefik /tmp/tr-inst
        if [ ! -x /usr/local/bin/traefik ]; then
            cd /tmp/tr-inst
            curl -fsSL -o tr.tgz "https://github.com/traefik/traefik/releases/download/v{TRAEFIK_VER}/traefik_v{TRAEFIK_VER}_linux_amd64.tar.gz"
            tar -xzf tr.tgz
            install -m 755 traefik /usr/local/bin/traefik
            rm -rf /tmp/tr-inst
        fi
        cd /etc/traefik/certs
        if [ ! -f enterprise-ca.crt ]; then
            # 1) Enterprise Root CA
            openssl req -x509 -newkey rsa:2048 -nodes -days 365 -keyout enterprise-ca.key -out enterprise-ca.crt -subj "/CN=Enterprise-Internal-CA" 2>/dev/null
            # 2) Traefik Gateway Server Cert (SAN IP:10.170.20.10)
            openssl req -newkey rsa:2048 -nodes -keyout gateway.key -out gateway.csr -subj "/CN=gw.corp.example" 2>/dev/null
            printf "subjectAltName=DNS:gw.corp.example,IP:10.170.20.10\\nextendedKeyUsage=serverAuth\\n" > gw.ext
            openssl x509 -req -in gateway.csr -CA enterprise-ca.crt -CAkey enterprise-ca.key -CAcreateserial -out gateway.crt -days 365 -extfile gw.ext 2>/dev/null
            # 3) Authorized Client mTLS Cert
            openssl req -newkey rsa:2048 -nodes -keyout client.key -out client.csr -subj "/CN=authorized-partner-client" 2>/dev/null
            printf "extendedKeyUsage=clientAuth\\n" > cli.ext
            openssl x509 -req -in client.csr -CA enterprise-ca.crt -CAkey enterprise-ca.key -CAcreateserial -out client.crt -days 365 -extfile cli.ext 2>/dev/null
            # 4) Untrusted Self-Signed Rogue Client Cert
            openssl req -x509 -newkey rsa:2048 -nodes -days 365 -keyout rogue.key -out rogue.crt -subj "/CN=rogue-attacker" 2>/dev/null
        fi
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.170.20.10/24 dev eth0
        ip route replace default via 10.170.20.1
    """)
    dexec(gw, "cat > /etc/traefik/traefik.yml", input_bytes=(CONFIGS / "traefik.yml").read_bytes())
    dexec(gw, "cat > /etc/traefik/dynamic.yml", input_bytes=(CONFIGS / "dynamic.yml").read_bytes())
    dexec(gw, "rm -f /var/log/traefik/access.jsonl && killall traefik 2>/dev/null || true")
    dexec(gw, "/usr/local/bin/traefik --configFile=/etc/traefik/traefik.yml >/var/log/traefik/traefik.log 2>&1", detach=True)
    print(" ", dexec(gw, "/usr/local/bin/traefik version | head -n 2").strip().replace("\n", " | "), flush=True)

    # Pull certs from Traefik-GW and install curl + certs onto WAN-Client & Admin-Jump, then shut down their OOB eth1
    ca_crt = dexec(gw, "cat /etc/traefik/certs/enterprise-ca.crt").encode()
    cli_crt = dexec(gw, "cat /etc/traefik/certs/client.crt").encode()
    cli_key = dexec(gw, "cat /etc/traefik/certs/client.key").encode()
    rogue_crt = dexec(gw, "cat /etc/traefik/certs/rogue.crt").encode()
    rogue_key = dexec(gw, "cat /etc/traefik/certs/rogue.key").encode()

    for cname, cidr, gw_ip in (("WAN-Client", "198.51.100.10/24", "198.51.100.1"), ("Admin-Jump", "172.16.170.20/24", "172.16.170.1")):
        cn = nodes[cname]
        dexec(cn, f"""
            set -e
            ip route del default 2>/dev/null || true
            ip link set eth1 up
            udhcpc -i eth1 -n -q -t 8 || true
            apk add --no-cache curl
            mkdir -p /etc/mtls
            ip addr flush dev eth1 || true
            ip link set eth1 down || true
            ip addr flush dev eth0 || true
            ip link set eth0 up
            ip addr add {cidr} dev eth0
            ip route replace default via {gw_ip}
        """)
        dexec(cn, "cat > /etc/mtls/ca.crt", input_bytes=ca_crt)
        dexec(cn, "cat > /etc/mtls/client.crt", input_bytes=cli_crt)
        dexec(cn, "cat > /etc/mtls/client.key", input_bytes=cli_key)
        dexec(cn, "cat > /etc/mtls/rogue.crt", input_bytes=rogue_crt)
        dexec(cn, "cat > /etc/mtls/rogue.key", input_bytes=rogue_key)

    time.sleep(2)
    print("[OK] Traefik v3.8.3 mTLS Edge Gateway deployed! Run scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
