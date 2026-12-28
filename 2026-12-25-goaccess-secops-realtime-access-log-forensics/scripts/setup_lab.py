#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions GoAccess + NGINX DMZ Web & SOC Analytics Portal & Enforces Air-Gapped OOB Teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-goaccess-secops-realtime-access-log-forensics")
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
    for name in ("WAN-Traffic-Mix", "Edge-FRR-FW", "DMZ-Web-GoAccess", "SOC-Analyst"):
        wait_container(cids[name])

    wan, fw, dmz, soc = cids["WAN-Traffic-Mix"], cids["Edge-FRR-FW"], cids["DMZ-Web-GoAccess"], cids["SOC-Analyst"]

    print("[setup] Provisioning WAN-Traffic-Mix (curl) via temporary OOB eth1...")
    provision_pkgs(wan, "eth1", "curl", "curl")

    print("[setup] Provisioning Edge-FRR-FW (tcpdump + iptables) via temporary OOB eth3...")
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")

    print("[setup] Provisioning DMZ-Web-GoAccess (nginx + goaccess) via temporary OOB eth1...")
    provision_pkgs(dmz, "eth1", "goaccess", "nginx goaccess")

    print("[setup] Provisioning SOC-Analyst (curl) via temporary OOB eth1...")
    provision_pkgs(soc, "eth1", "curl", "curl")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((wan, "eth1"), (fw, "eth3"), (dmz, "eth1"), (soc, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Addressing & routing
    dexec(wan, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.51.30.10/24 dev eth0 && ip route replace default via 10.51.30.1")
    dexec(dmz, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.51.10/24 dev eth0 && ip route replace default via 172.16.51.1")
    dexec(soc, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.51.10.10/24 dev eth0 && ip route replace default via 10.51.10.1")

    # Edge-FRR-FW: ALLOW WAN -> DMZ :80, ALLOW SOC -> DMZ :8090, DROP WAN -> DMZ :8090!
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.51.30.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.51.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 10.51.10.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.51.30.0/24 -d 172.16.51.10 -p tcp --dport 80 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.51.10.0/24 -d 172.16.51.10 -p tcp --dport 8090 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.51.30.0/24 -d 172.16.51.10 -p tcp --dport 8090 -j DROP",
    )

    # Deploy NGINX config cleanly & clear access.log
    subprocess.run(["docker", "cp", str(CFG_DIR / "nginx-dmz-web.conf"), f"{dmz}:/etc/nginx/nginx.conf"], check=True)
    dexec(
        dmz,
        "mkdir -p /var/log/nginx /var/www/soc /run && "
        "kill $(pidof nginx) 2>/dev/null || true; sleep 0.5; "
        ": > /var/log/nginx/access.log && nginx -t && nginx",
    )
    time.sleep(1.5)
    print("[setup] DMZ NGINX (:80) + SOC GoAccess Portal (:8090) online!")


if __name__ == "__main__":
    main()
