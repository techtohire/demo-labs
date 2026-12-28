#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions NGINX mTLS Gateway, OpenSSL PKI (Root CA, Server, Valid & Rogue Client certs),
Edge-FRR-FW firewall, and Private-App, then shuts DOWN all OOB interfaces for air-gapped verification.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-nginx-mtls-client-cert-ratelimit-gateway")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"


def api(method: str, path: str, payload=None):
    url = f"{GNS3_SERVER}{path}"
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def get_cids(pid: str) -> dict:
    return {
        n["name"]: n["properties"]["container_id"]
        for n in api("GET", f"/v2/projects/{pid}/nodes")
        if n.get("properties", {}).get("container_id")
    }


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
    return (res.stdout + res.stderr).strip()


def dcp(local_path: Path, cid: str, remote_path: str):
    subprocess.run(["docker", "cp", str(local_path), f"{cid}:{remote_path}"], check=True)


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    print(f"[setup] Starting nodes in {PROJECT_NAME}...")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(4)
    cids = get_cids(pid)

    oob_specs = {
        "Client-Host": ("eth1", "curl openssl iproute2", "curl"),
        "Edge-FRR-FW": ("eth3", "iptables tcpdump iproute2", "tcpdump"),
        "NGINX-mTLS-GW": ("eth1", "nginx openssl iproute2", "nginx"),
        "Private-App": ("eth1", "python3 iproute2", "python3"),
    }
    for name, (oob_if, pkgs, sentinel) in oob_specs.items():
        cid = cids[name]
        if dexec(cid, f"which {sentinel} >/dev/null 2>&1 && echo OK || echo MISS") != "OK":
            print(f"[setup] Provisioning {name} via temporary OOB {oob_if}...")
            dexec(cid, f"ip route flush default || true; ip link set {oob_if} up && udhcpc -i {oob_if} -q -n -t 8 >/dev/null 2>&1 || true")
            dexec(cid, "echo 'nameserver 8.8.8.8' > /etc/resolv.conf")
            dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")
        else:
            print(f"[setup] {name} already provisioned ({sentinel} found).")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for name, (oob_if, _, _) in oob_specs.items():
        dexec(cids[name], f"ip addr flush dev {oob_if}; ip link set {oob_if} down; ip route flush default || true")

    # Generate clean ephemeral lab PKI inside NGINX-mTLS-GW and copy client certs to Client-Host
    print("[setup] Generating ephemeral Lab Root CA, Server cert (SAN IP:172.16.41.10), Valid & Rogue Client certs...")
    dexec(cids["NGINX-mTLS-GW"], """
        mkdir -p /etc/nginx/certs /var/log/nginx /run
        cd /etc/nginx/certs
        # Lab Root CA
        openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout ca.key -out ca.crt -subj "/CN=Lab-mTLS-Root-CA" 2>/dev/null
        # Server Cert with SAN for 172.16.41.10 and gw.corp.lab
        cat > srv.ext <<'EOF'
subjectAltName=DNS:gw.corp.lab,IP:172.16.41.10
extendedKeyUsage=serverAuth
EOF
        openssl req -newkey rsa:2048 -nodes -keyout server.key -out server.csr -subj "/CN=gw.corp.lab" 2>/dev/null
        openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 30 -extfile srv.ext 2>/dev/null
        # Valid Client Cert signed by Lab Root CA
        cat > cli.ext <<'EOF'
extendedKeyUsage=clientAuth
EOF
        openssl req -newkey rsa:2048 -nodes -keyout client-valid.key -out client-valid.csr -subj "/CN=ops-alice.corp.lab/O=SecOps" 2>/dev/null
        openssl x509 -req -in client-valid.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out client-valid.crt -days 30 -extfile cli.ext 2>/dev/null
        # Untrusted Rogue Self-Signed Client Cert (NOT signed by Lab Root CA!)
        openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout client-rogue.key -out client-rogue.crt -subj "/CN=rogue-attacker.evil" 2>/dev/null
    """)
    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)
        for fname in ["ca.crt", "client-valid.crt", "client-valid.key", "client-rogue.crt", "client-rogue.key"]:
            subprocess.run(["docker", "cp", f"{cids['NGINX-mTLS-GW']}:/etc/nginx/certs/{fname}", str(td_path / fname)], check=True)
        dexec(cids["Client-Host"], "mkdir -p /etc/client-certs")
        for fname in ["ca.crt", "client-valid.crt", "client-valid.key", "client-rogue.crt", "client-rogue.key"]:
            dcp(td_path / fname, cids["Client-Host"], f"/etc/client-certs/{fname}")

    # Configure Edge-FRR-FW (WAN .30.1 | DMZ 172.16.41.1 | Private .20.1)
    print("[setup] Configuring Edge-FRR-FW (Blocks direct WAN -> Private-App :8080)...")
    dexec(cids["Edge-FRR-FW"], """
        hostname Edge-FRR-FW
        for i in eth0 eth1 eth2; do ip addr flush dev $i; ip link set $i up; done
        ip addr add 10.41.30.1/24 dev eth0
        ip addr add 172.16.41.1/24 dev eth1
        ip addr add 10.41.20.1/24 dev eth2
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        iptables-nft -F
        iptables-nft -P FORWARD DROP
        iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
        # Permit WAN -> NGINX-mTLS-GW :443 ONLY
        iptables-nft -A FORWARD -i eth0 -o eth1 -d 172.16.41.10 -p tcp --dport 443 -j ACCEPT
        # Permit NGINX-mTLS-GW -> Private-App :8080 ONLY
        iptables-nft -A FORWARD -i eth1 -o eth2 -s 172.16.41.10 -d 10.41.20.10 -p tcp --dport 8080 -j ACCEPT
        # Explicit DROP direct WAN -> Private-App :8080 bypass attempts
        iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.41.20.10 -p tcp --dport 8080 -j DROP
    """)

    # Configure Client-Host
    dexec(cids["Client-Host"], """
        hostname Client-Host
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.41.30.10/24 dev eth0
        ip route replace default via 10.41.30.1 dev eth0
    """)

    # Configure Private-App
    dcp(CFG_DIR / "private_app.py", cids["Private-App"], "/usr/local/bin/private_app.py")
    dexec(cids["Private-App"], """
        hostname Private-App
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.41.20.10/24 dev eth0
        ip route replace default via 10.41.20.1 dev eth0
        chmod 755 /usr/local/bin/private_app.py
        kill $(pidof python3) 2>/dev/null || true
        nohup python3 /usr/local/bin/private_app.py >/var/log/private_app.log 2>&1 &
    """)

    # Configure NGINX-mTLS-GW
    dcp(CFG_DIR / "nginx-mtls.conf", cids["NGINX-mTLS-GW"], "/etc/nginx/nginx.conf")
    dexec(cids["NGINX-mTLS-GW"], """
        hostname NGINX-mTLS-GW
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 172.16.41.10/24 dev eth0
        ip route replace default via 172.16.41.1 dev eth0
        nginx -t
        kill $(pidof nginx) 2>/dev/null || true
        sleep 0.5
        nginx -c /etc/nginx/nginx.conf
    """)

    time.sleep(2)
    print("[setup] Lab provisioning complete!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[setup] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
