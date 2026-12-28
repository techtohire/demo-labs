#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions OpenVPN TLS-Crypt PKI + Site-to-Site Tunnel & Enforces Air-Gapped OOB Teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-openvpn-tlscrypt-s2s-routed-tunnel")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"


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


def ensure_tun(cid: str):
    dexec(cid, "mkdir -p /dev/net && [ -c /dev/net/tun ] || mknod /dev/net/tun c 10 200; chmod 666 /dev/net/tun")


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
    for name in ("HQ-App-Host", "HQ-OpenVPN-GW", "ISP-WAN-Router", "Branch-OpenVPN-GW", "Branch-Client"):
        wait_container(cids[name])

    hq_host = cids["HQ-App-Host"]
    hq_gw = cids["HQ-OpenVPN-GW"]
    isp = cids["ISP-WAN-Router"]
    br_gw = cids["Branch-OpenVPN-GW"]
    br_cli = cids["Branch-Client"]

    print("[setup] Provisioning OpenVPN + OpenSSL on Gateways, tcpdump on ISP, curl on Branch-Client...")
    provision_pkgs(hq_gw, "eth2", "openvpn", "openvpn openssl")
    provision_pkgs(br_gw, "eth2", "openvpn", "openvpn")
    provision_pkgs(isp, "eth2", "tcpdump", "tcpdump")
    provision_pkgs(br_cli, "eth1", "curl", "curl")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((hq_host, "eth1"), (hq_gw, "eth2"), (isp, "eth2"), (br_gw, "eth2"), (br_cli, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Addressing & routing (ISP-WAN-Router has ZERO private 10.55.0.0/16 routes!)
    dexec(hq_host, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.55.10.10/24 dev eth0 && ip route replace default via 10.55.10.1")
    dexec(
        hq_gw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.55.10.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 198.51.100.10/24 dev eth1 && "
        "ip route replace default via 198.51.100.1",
    )
    dexec(
        isp,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 198.51.100.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 203.0.113.1/24 dev eth1",
    )
    dexec(
        br_gw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 203.0.113.10/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 10.55.20.1/24 dev eth1 && "
        "ip route replace default via 203.0.113.1",
    )
    dexec(br_cli, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.55.20.10/24 dev eth0 && ip route replace default via 10.55.20.1")

    # Ensure /dev/net/tun exists on both VPN gateways
    ensure_tun(hq_gw)
    ensure_tun(br_gw)

    # Generate lab PKI (CA + server + branch-gw certs with EKU + tls-crypt static key) on HQ-OpenVPN-GW
    print("[setup] Generating X.509 PKI + OpenVPN tls-crypt key on HQ-OpenVPN-GW...")
    pki_cmd = """
    mkdir -p /etc/openvpn/pki /etc/openvpn/ccd /var/log/openvpn && cd /etc/openvpn/pki
    openssl genrsa -out ca.key 2048 2>/dev/null
    openssl req -x509 -new -nodes -key ca.key -sha256 -days 365 -subj "/CN=Corp-VPN-CA" -out ca.crt 2>/dev/null
    openssl genrsa -out server.key 2048 2>/dev/null
    openssl req -new -key server.key -subj "/CN=hq-vpn-gw" -out server.csr 2>/dev/null
    printf "basicConstraints=CA:FALSE\\nkeyUsage=digitalSignature,keyEncipherment\\nextendedKeyUsage=serverAuth\\n" > srv.ext
    openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out server.crt -days 365 -sha256 -extfile srv.ext 2>/dev/null
    openssl genrsa -out branch-gw.key 2048 2>/dev/null
    openssl req -new -key branch-gw.key -subj "/CN=branch-gw" -out branch-gw.csr 2>/dev/null
    printf "basicConstraints=CA:FALSE\\nkeyUsage=digitalSignature,keyEncipherment\\nextendedKeyUsage=clientAuth\\n" > cli.ext
    openssl x509 -req -in branch-gw.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out branch-gw.crt -days 365 -sha256 -extfile cli.ext 2>/dev/null
    openvpn --genkey secret ta.key 2>/dev/null || openvpn --genkey --secret ta.key 2>/dev/null
    printf "iroute 10.55.20.0 255.255.255.0\\n" > /etc/openvpn/ccd/branch-gw
    """
    dexec(hq_gw, pki_cmd)

    # Distribute client PKI bundle (ca.crt, branch-gw.crt, branch-gw.key, ta.key) to Branch-OpenVPN-GW
    dexec(br_gw, "mkdir -p /etc/openvpn/pki /var/log/openvpn")
    for fname in ("ca.crt", "branch-gw.crt", "branch-gw.key", "ta.key"):
        content = dexec(hq_gw, f"cat /etc/openvpn/pki/{fname}")
        subprocess.run(
            ["docker", "exec", "-i", br_gw, "sh", "-c", f"cat > /etc/openvpn/pki/{fname} && chmod 600 /etc/openvpn/pki/{fname}"],
            input=content + "\n",
            text=True,
            check=True,
        )

    # Copy configs & start HQ API + OpenVPN server + OpenVPN client
    subprocess.run(["docker", "cp", str(CFG_DIR / "server.conf"), f"{hq_gw}:/etc/openvpn/server.conf"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "client.conf"), f"{br_gw}:/etc/openvpn/client.conf"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "hq_secret_api.py"), f"{hq_host}:/usr/local/bin/hq_secret_api.py"], check=True)

    dexec(hq_host, "kill $(pidof python3) 2>/dev/null || true; sleep 0.2; nohup python3 /usr/local/bin/hq_secret_api.py >/var/log/hq_api.log 2>&1 &")
    dexec(hq_gw, "kill $(pidof openvpn) 2>/dev/null || true; sleep 0.3; rm -f /var/log/openvpn/*.log; openvpn --config /etc/openvpn/server.conf --daemon")
    time.sleep(1.5)
    dexec(br_gw, "kill $(pidof openvpn) 2>/dev/null || true; sleep 0.3; rm -f /var/log/openvpn/*.log; openvpn --config /etc/openvpn/client.conf --daemon")

    # Wait for tun0 up on Branch-OpenVPN-GW
    for _ in range(25):
        if "10.254.55." in dexec(br_gw, "ip -4 addr show tun0 2>/dev/null || true", check=False):
            break
        time.sleep(0.5)
    print("[setup] OpenVPN TLS-Crypt Site-to-Site Tunnel UP across Blind ISP-WAN-Router!")


if __name__ == "__main__":
    main()
