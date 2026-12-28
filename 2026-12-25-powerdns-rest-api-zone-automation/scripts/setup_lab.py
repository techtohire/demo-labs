#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions PowerDNS Authoritative + SQLite3 + REST API :8081 & Enforces Air-Gapped OOB Teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-powerdns-rest-api-zone-automation")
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
    for name in ("NetAuto-Controller", "Edge-FRR-FW", "Auth-PowerDNS", "Client-Resolver"):
        wait_container(cids[name])

    ctrl, fw, pdns, cli = cids["NetAuto-Controller"], cids["Edge-FRR-FW"], cids["Auth-PowerDNS"], cids["Client-Resolver"]

    print("[setup] Provisioning NetAuto-Controller (curl + bind-tools) via temporary OOB eth1...")
    provision_pkgs(ctrl, "eth1", "dig", "curl bind-tools")

    print("[setup] Provisioning Edge-FRR-FW (tcpdump + iptables) via temporary OOB eth3...")
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")

    print("[setup] Provisioning Auth-PowerDNS (pdns + sqlite3) via temporary OOB eth1...")
    provision_pkgs(pdns, "eth1", "pdns_server", "pdns pdns-backend-sqlite3 sqlite curl")

    print("[setup] Provisioning Client-Resolver (curl + bind-tools) via temporary OOB eth1...")
    provision_pkgs(cli, "eth1", "dig", "curl bind-tools")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((ctrl, "eth1"), (fw, "eth3"), (pdns, "eth1"), (cli, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Addressing & routing
    dexec(ctrl, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.50.10.10/24 dev eth0 && ip route replace default via 10.50.10.1")
    dexec(pdns, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.50.10/24 dev eth0 && ip route replace default via 172.16.50.1")
    dexec(cli, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.50.30.10/24 dev eth0 && ip route replace default via 10.50.30.1")

    # Edge-FRR-FW: ALLOW NetAuto -> PowerDNS :8081/:53, ALLOW Client -> PowerDNS :53, DROP Client -> PowerDNS :8081!
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.50.10.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.50.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 10.50.30.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.50.10.0/24 -d 172.16.50.10 -p tcp --dport 8081 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.50.10.0/24 -d 172.16.50.10 -p tcp --dport 53 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.50.10.0/24 -d 172.16.50.10 -p udp --dport 53 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.50.30.0/24 -d 172.16.50.10 -p udp --dport 53 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.50.30.0/24 -d 172.16.50.10 -p tcp --dport 53 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.50.30.0/24 -d 172.16.50.10 -p tcp --dport 8081 -j DROP",
    )

    # Initialize clean SQLite3 PowerDNS schema, copy configs/pdns.conf & start pdns_server!
    subprocess.run(["docker", "cp", str(CFG_DIR / "pdns.conf"), f"{pdns}:/etc/pdns/pdns.conf"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "pdns-schema.sql"), f"{pdns}:/tmp/pdns-schema.sql"], check=True)
    dexec(
        pdns,
        "kill $(pidof pdns_server) 2>/dev/null || true; sleep 0.5; "
        "mkdir -p /var/lib/powerdns && rm -f /var/lib/powerdns/pdns.sqlite3 && "
        "sqlite3 /var/lib/powerdns/pdns.sqlite3 < /tmp/pdns-schema.sql && "
        "nohup pdns_server --config-dir=/etc/pdns >/var/log/pdns.log 2>&1 &",
    )
    time.sleep(2.5)
    print("[setup] PowerDNS Authoritative + SQLite3 + REST API (:8081) ready!")


if __name__ == "__main__":
    main()
