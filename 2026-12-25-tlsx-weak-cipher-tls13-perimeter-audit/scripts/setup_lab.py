#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions tlsx v1.5.0, NGINX weak vs hardened TLS configs, OpenSSL certs & Edge-FRR-FW."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-tlsx-weak-cipher-tls13-perimeter-audit")
TLSX_URL = os.environ.get(
    "TLSX_URL",
    "https://github.com/projectdiscovery/tlsx/releases/download/v1.5.0/tlsx_1.5.0_linux_amd64.zip",
)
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
        "TLS-Auditor": ("eth1", "curl unzip iproute2", "tlsx"),
        "Edge-FRR-FW": ("eth3", "iptables tcpdump iproute2", "tcpdump"),
        "DMZ-Web": ("eth1", "nginx openssl iproute2", "nginx"),
        "Internal-Admin": ("eth1", "nginx openssl iproute2", "nginx"),
    }
    for name, (oob_if, pkgs, sentinel) in oob_specs.items():
        cid = cids[name]
        if dexec(cid, f"which {sentinel} >/dev/null 2>&1 && echo OK || echo MISS") != "OK":
            print(f"[setup] Provisioning {name} via temporary OOB {oob_if}...")
            dexec(cid, f"ip route flush default || true; ip link set {oob_if} up && udhcpc -i {oob_if} -q -n -t 8 >/dev/null 2>&1 || true")
            dexec(cid, "echo 'nameserver 8.8.8.8' > /etc/resolv.conf")
            dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")
            if name == "TLS-Auditor":
                dexec(cid, f"""
                    curl -sfL "{TLSX_URL}" -o /tmp/tlsx.zip
                    unzip -qo /tmp/tlsx.zip -d /tmp/tlsx_bin
                    mv /tmp/tlsx_bin/tlsx /usr/local/bin/tlsx
                    chmod 755 /usr/local/bin/tlsx
                    rm -rf /tmp/tlsx.zip /tmp/tlsx_bin
                """)
        else:
            print(f"[setup] {name} already provisioned ({sentinel} found).")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for name, (oob_if, _, _) in oob_specs.items():
        dexec(cids[name], f"ip addr flush dev {oob_if}; ip link set {oob_if} down; ip route flush default || true")

    # Configure Edge-FRR-FW (WAN .30.1 | DMZ 172.16.43.1 | Internal .20.1)
    dexec(cids["Edge-FRR-FW"], """
        hostname Edge-FRR-FW
        for i in eth0 eth1 eth2; do ip addr flush dev $i; ip link set $i up; done
        ip addr add 10.43.30.1/24 dev eth0
        ip addr add 172.16.43.1/24 dev eth1
        ip addr add 10.43.20.1/24 dev eth2
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        iptables-nft -F
        iptables-nft -P FORWARD DROP
        iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
        iptables-nft -A FORWARD -i eth0 -o eth1 -d 172.16.43.10 -p tcp --dport 443 -j ACCEPT
        iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.43.20.10 -p tcp --dport 8443 -j DROP
    """)

    # Configure TLS-Auditor
    dexec(cids["TLS-Auditor"], """
        hostname TLS-Auditor
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.43.30.10/24 dev eth0
        ip route replace default via 10.43.30.1 dev eth0
    """)

    # Configure DMZ-Web (Generate BOTH self-signed cert & Lab-Enterprise-CA signed SAN cert)
    dcp(CFG_DIR / "nginx-tls-weak.conf", cids["DMZ-Web"], "/etc/nginx/nginx-weak.conf")
    dcp(CFG_DIR / "nginx-tls-hardened.conf", cids["DMZ-Web"], "/etc/nginx/nginx-hardened.conf")
    dexec(cids["DMZ-Web"], """
        hostname DMZ-Web
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 172.16.43.10/24 dev eth0
        ip route replace default via 172.16.43.1 dev eth0
        mkdir -p /etc/nginx/certs /var/log/nginx /run
        cd /etc/nginx/certs
        # Phase 1 Self-Signed Cert (Issuer == Subject -> flagged self_signed=true by tlsx!)
        openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout selfsigned.key -out selfsigned.crt -subj "/CN=legacy.corp.lab" 2>/dev/null
        # Phase 2 Enterprise CA-Signed SAN Cert (Issuer != Subject -> self_signed=false!)
        openssl req -x509 -newkey rsa:2048 -nodes -days 365 -keyout ca.key -out ca.crt -subj "/CN=Corp-Enterprise-Root-CA/O=CorpSec" 2>/dev/null
        cat > san.ext <<'EOF'
subjectAltName=DNS:portal.corp.lab,IP:172.16.43.10
extendedKeyUsage=serverAuth
EOF
        openssl req -newkey rsa:2048 -nodes -keyout ca-signed.key -out portal.csr -subj "/CN=portal.corp.lab/O=CorpSec" 2>/dev/null
        openssl x509 -req -in portal.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out ca-signed.crt -days 90 -extfile san.ext 2>/dev/null
        nginx -s stop 2>/dev/null || true
        sleep 1
        kill -9 $(pidof nginx) 2>/dev/null || true
        rm -f /run/nginx.pid
        nginx -c /etc/nginx/nginx-weak.conf
    """)

    # Configure Internal-Admin (Private :8443 blocked from WAN)
    dexec(cids["Internal-Admin"], """
        hostname Internal-Admin
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.43.20.10/24 dev eth0
        ip route replace default via 10.43.20.1 dev eth0
    """)

    time.sleep(2)
    print("[setup] Lab provisioning complete!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[setup] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
