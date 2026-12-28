#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions mkcert v1.4.4 Internal CA + Multi-SAN TLS Server & Enforces Air-Gapped OOB Teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-mkcert-internal-pki-san-tls-lab")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"
MKCERT_URL = "https://github.com/FiloSottile/mkcert/releases/download/v1.4.4/mkcert-v1.4.4-linux-amd64"


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{res.stdout}\n{res.stderr}")
    return (res.stdout + res.stderr).strip()


def wait_container(cid: str):
    for _ in range(30):
        if subprocess.run(["docker", "exec", cid, "true"], capture_output=True).returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError(f"Container {cid} did not become ready")


def provision_pkgs(cid: str, oob_if: str, sentinel: str, pkgs: str):
    if subprocess.run(["docker", "exec", cid, "sh", "-c", f"command -v {sentinel} >/dev/null 2>&1"]).returncode == 0:
        return
    dexec(
        cid,
        f"ip route flush default || true; ip link set {oob_if} up && udhcpc -q -n -i {oob_if} && "
        f"apk add --no-cache {pkgs}",
    )


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found — run scripts/build_gns3_lab.py first!")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    print(f"[setup] Starting nodes in {PROJECT_NAME}...")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = api("GET", f"/v2/projects/{pid}/nodes")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id")}
    for name in ("PKI-Admin", "Edge-FRR-FW", "DMZ-TLS-Server", "Corp-Client"):
        wait_container(cids[name])

    pki, fw, tls, cli = cids["PKI-Admin"], cids["Edge-FRR-FW"], cids["DMZ-TLS-Server"], cids["Corp-Client"]

    print("[setup] Provisioning mkcert v1.4.4 on PKI-Admin, nginx on DMZ-TLS-Server, curl/openssl on Corp-Client...")
    if subprocess.run(["docker", "exec", pki, "test", "-x", "/usr/local/bin/mkcert"]).returncode != 0:
        dexec(
            pki,
            f"ip route flush default || true; ip link set eth1 up && udhcpc -q -n -i eth1 && "
            f"apk add --no-cache curl openssl && "
            f"curl -fsSL {MKCERT_URL} -o /usr/local/bin/mkcert && chmod +x /usr/local/bin/mkcert",
        )
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")
    provision_pkgs(tls, "eth1", "nginx", "nginx openssl")
    provision_pkgs(cli, "eth1", "curl", "curl openssl")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((pki, "eth1"), (fw, "eth3"), (tls, "eth1"), (cli, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Addressing & routing
    dexec(pki, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.60.10.10/24 dev eth0 && ip route replace default via 10.60.10.1")
    dexec(tls, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.60.10/24 dev eth0 && ip route replace default via 172.16.60.1")
    dexec(cli, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.60.30.10/24 dev eth0 && ip route replace default via 10.60.30.1")

    # Deterministic air-gapped hostname mapping on Corp-Client (including rogue.evil.lab pointing to same IP!)
    dexec(cli, "printf '127.0.0.1 localhost\\n172.16.60.10 api.corp.lab portal.corp.lab rogue.evil.lab\\n' > /etc/hosts")

    # Edge-FRR-FW: DROP Corp-Client -> PKI-Admin (10.60.10.0/24); ALLOW Corp-Client -> DMZ-TLS-Server (:443) ONLY!
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.60.10.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.60.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 10.60.30.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth0 -s 10.60.30.0/24 -d 10.60.10.0/24 -j DROP && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.60.30.0/24 -d 172.16.60.10 -p tcp --dport 443 -j ACCEPT",
    )

    # Generate Root CA + Multi-SAN Leaf Cert inside isolated PKI-Admin using mkcert!
    print("[setup] Minting Root CA & Multi-SAN Cert (api.corp.lab, portal.corp.lab, 172.16.60.10) with mkcert...")
    dexec(
        pki,
        "mkdir -p /etc/corp-pki /etc/corp-pki/issued && "
        "CAROOT=/etc/corp-pki /usr/local/bin/mkcert -cert-file /etc/corp-pki/issued/corp-san.pem "
        "-key-file /etc/corp-pki/issued/corp-san-key.pem api.corp.lab portal.corp.lab 172.16.60.10",
    )

    # Distribute ONLY leaf cert+key to DMZ-TLS-Server, and ONLY public rootCA.pem (NEVER rootCA-key.pem!) to Corp-Client!
    dexec(tls, "mkdir -p /etc/nginx/tls")
    for fname in ("corp-san.pem", "corp-san-key.pem"):
        content = dexec(pki, f"cat /etc/corp-pki/issued/{fname}")
        subprocess.run(
            ["docker", "exec", "-i", tls, "sh", "-c", f"cat > /etc/nginx/tls/{fname} && chmod 600 /etc/nginx/tls/{fname}"],
            input=content + "\n",
            text=True,
            check=True,
        )
    root_ca = dexec(pki, "cat /etc/corp-pki/rootCA.pem")
    dexec(cli, "mkdir -p /etc/corp-ca")
    subprocess.run(
        ["docker", "exec", "-i", cli, "sh", "-c", "cat > /etc/corp-ca/rootCA.pem && chmod 644 /etc/corp-ca/rootCA.pem"],
        input=root_ca + "\n",
        text=True,
        check=True,
    )

    subprocess.run(["docker", "cp", str(CFG_DIR / "nginx-tls.conf"), f"{tls}:/etc/nginx/nginx.conf"], check=True)
    dexec(tls, "kill $(pidof nginx) 2>/dev/null || true; sleep 0.3; nginx -t && nginx")
    time.sleep(1.0)
    print("[setup] mkcert Root CA isolated on PKI-Admin; DMZ-TLS-Server (:443) serving Multi-SAN cert!")


if __name__ == "__main__":
    main()
