#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Nmap v7.92 + NSE Scripts + Multi-Port DMZ Services & Enforces Air-Gapped OOB Teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-nmap-syn-nse-perimeter-firewall-audit")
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
    for name in ("Recon-Nmap", "Edge-FRR-FW", "DMZ-Services", "Internal-Core"):
        wait_container(cids[name])

    recon, fw, dmz, core = cids["Recon-Nmap"], cids["Edge-FRR-FW"], cids["DMZ-Services"], cids["Internal-Core"]

    print("[setup] Provisioning Recon-Nmap (nmap + nmap-scripts + curl) via temporary OOB eth1...")
    provision_pkgs(recon, "eth1", "nmap", "nmap nmap-scripts curl")

    print("[setup] Provisioning Edge-FRR-FW (tcpdump + iptables) via temporary OOB eth3...")
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")

    print("[setup] Provisioning DMZ-Services (python3) via temporary OOB eth1...")
    provision_pkgs(dmz, "eth1", "python3", "python3")

    print("[setup] Provisioning Internal-Core (python3) via temporary OOB eth1...")
    provision_pkgs(core, "eth1", "python3", "python3")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((recon, "eth1"), (fw, "eth3"), (dmz, "eth1"), (core, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Addressing & routing
    dexec(recon, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.47.30.10/24 dev eth0 && ip route replace default via 10.47.30.1")
    dexec(dmz, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.47.10/24 dev eth0 && ip route replace default via 172.16.47.1")
    dexec(core, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.47.20.10/24 dev eth0 && ip route replace default via 10.47.20.1")

    # Edge-FRR-FW Phase 1 (OVER-PERMISSIVE DMZ RULE — exposes all 4 DMZ ports while blocking Internal-Core!)
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.47.30.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.47.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 10.47.20.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.47.30.0/24 -d 172.16.47.10 -p tcp -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.47.30.0/24 -d 10.47.20.0/24 -j DROP",
    )

    # Deploy multi-port DMZ services & Internal-Core listener (:5432)
    subprocess.run(["docker", "cp", str(CFG_DIR / "dmz_services.py"), f"{dmz}:/usr/local/bin/dmz_services.py"], check=True)
    dexec(dmz, "kill $(pidof python3) 2>/dev/null || true; sleep 0.3; nohup python3 /usr/local/bin/dmz_services.py >/var/log/dmz.log 2>&1 &")
    dexec(
        core,
        "kill $(pidof python3) 2>/dev/null || true; sleep 0.3; "
        "nohup python3 -c \"import socket; s=socket.socket(); s.setsockopt(1,2,1); s.bind(('0.0.0.0',5432)); s.listen(5); "
        "[c.close() for c,_ in iter(s.accept, None)]\" >/var/log/core.log 2>&1 &",
    )
    time.sleep(2)
    print("[setup] Lab ready in Phase 1 (exposed DMZ ports 8080/2222/6379/9000)!")


if __name__ == "__main__":
    main()
