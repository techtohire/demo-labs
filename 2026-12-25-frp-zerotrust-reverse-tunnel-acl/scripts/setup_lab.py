#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions FRP v0.72.1 (frps + frpc) & Enforces Zero-Inbound Air-Gapped Firewall."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-frp-zerotrust-reverse-tunnel-acl")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"
FRP_VER = "0.72.1"
FRP_URL = f"https://github.com/fatedier/frp/releases/download/v{FRP_VER}/frp_{FRP_VER}_linux_amd64.tar.gz"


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


def install_frp(cid: str, binary: str):
    if subprocess.run(["docker", "exec", cid, "test", "-x", f"/usr/local/bin/{binary}"]).returncode == 0:
        return
    dexec(
        cid,
        f"ip route flush default || true; ip link set eth1 up && udhcpc -q -n -i eth1 && "
        f"apk add --no-cache curl tar && "
        f"curl -fsSL {FRP_URL} -o /tmp/frp.tgz && tar -xzf /tmp/frp.tgz -C /tmp && "
        f"mv /tmp/frp_{FRP_VER}_linux_amd64/{binary} /usr/local/bin/{binary} && "
        f"chmod +x /usr/local/bin/{binary} && rm -rf /tmp/frp.tgz /tmp/frp_*",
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
    for name in ("Private-App-Host", "Edge-FRR-FW", "DMZ-FRP-Edge", "WAN-User"):
        wait_container(cids[name])

    priv, fw, edge, wan = cids["Private-App-Host"], cids["Edge-FRR-FW"], cids["DMZ-FRP-Edge"], cids["WAN-User"]

    print(f"[setup] Provisioning FRP v{FRP_VER} (frpc on Private-App-Host, frps on DMZ-FRP-Edge)...")
    install_frp(priv, "frpc")
    install_frp(edge, "frps")
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")
    provision_pkgs(wan, "eth1", "curl", "curl")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((priv, "eth1"), (fw, "eth3"), (edge, "eth1"), (wan, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Addressing & routing
    dexec(priv, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.58.10.10/24 dev eth0 && ip route replace default via 10.58.10.1")
    dexec(edge, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.58.10/24 dev eth0 && ip route replace default via 172.16.58.1")
    dexec(wan, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.58.30.10/24 dev eth0 && ip route replace default via 10.58.30.1")

    # Edge-FRR-FW: ZERO inbound to Private-App-Host; shield frps :7000 from WAN; allow outbound frpc :7000 & WAN -> :18080!
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.58.10.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.58.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 10.58.30.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth0 -s 10.58.30.0/24 -d 10.58.10.0/24 -j DROP && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.58.30.0/24 -d 172.16.58.10 -p tcp --dport 7000 -j DROP && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.58.10.10 -d 172.16.58.10 -p tcp --dport 7000 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.58.30.0/24 -d 172.16.58.10 -p tcp --dport 18080 -j ACCEPT",
    )

    # Deploy configs and start private_app.py + frps + frpc
    dexec(edge, "mkdir -p /etc/frp /var/log/frp")
    dexec(priv, "mkdir -p /etc/frp /var/log/frp")
    subprocess.run(["docker", "cp", str(CFG_DIR / "frps.toml"), f"{edge}:/etc/frp/frps.toml"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "frpc.toml"), f"{priv}:/etc/frp/frpc.toml"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "private_app.py"), f"{priv}:/usr/local/bin/private_app.py"], check=True)

    dexec(priv, "kill $(pidof python3 frpc) 2>/dev/null || true; sleep 0.3; nohup python3 /usr/local/bin/private_app.py >/var/log/private_app.log 2>&1 &")
    dexec(edge, "kill $(pidof frps) 2>/dev/null || true; sleep 0.3; rm -f /var/log/frp/frps.log; nohup /usr/local/bin/frps -c /etc/frp/frps.toml >/dev/null 2>&1 &")
    time.sleep(1.5)
    dexec(priv, "rm -f /var/log/frp/frpc.log; nohup /usr/local/bin/frpc -c /etc/frp/frpc.toml >/dev/null 2>&1 &")
    time.sleep(2.0)
    print(f"[setup] FRP v{FRP_VER} TLS reverse tunnel UP (Private-App-Host -> DMZ-FRP-Edge :18080)!")


if __name__ == "__main__":
    main()
