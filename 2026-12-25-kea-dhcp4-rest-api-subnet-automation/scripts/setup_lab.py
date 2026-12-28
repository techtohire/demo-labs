#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions ISC Kea DHCPv4 + Control-Agent REST API & Enforces Air-Gapped OOB Teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-kea-dhcp4-rest-api-subnet-automation")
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
    for name in ("NetAuto-Controller", "Guest-Untrusted", "Edge-FRR-FW", "Kea-DHCP-Server", "DHCP-Client-Dyn", "DHCP-Client-Static"):
        wait_container(cids[name])

    ctrl = cids["NetAuto-Controller"]
    guest = cids["Guest-Untrusted"]
    fw = cids["Edge-FRR-FW"]
    kea = cids["Kea-DHCP-Server"]
    cli_dyn = cids["DHCP-Client-Dyn"]
    cli_res = cids["DHCP-Client-Static"]

    print("[setup] Provisioning NetAuto-Controller (curl) & Guest-Untrusted (curl) via temp OOB...")
    provision_pkgs(ctrl, "eth1", "curl", "curl")
    provision_pkgs(guest, "eth1", "curl", "curl")

    print("[setup] Provisioning Edge-FRR-FW (tcpdump + iptables) via temp OOB eth3...")
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")

    print("[setup] Provisioning Kea-DHCP-Server (kea-dhcp4 + kea-ctrl-agent) via temp OOB eth1...")
    provision_pkgs(kea, "eth1", "kea-dhcp4", "kea-dhcp4 kea-ctrl-agent")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((ctrl, "eth1"), (guest, "eth1"), (fw, "eth3"), (kea, "eth1"), (cli_dyn, "eth1"), (cli_res, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Configure L3 interfaces (DHCP clients intentionally start with NO IP on eth0!)
    dexec(ctrl, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.54.10.10/24 dev eth0 && ip route replace default via 10.54.10.1")
    dexec(guest, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.54.30.10/24 dev eth0 && ip route replace default via 10.54.30.1")
    dexec(kea, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.54.10/24 dev eth0 && ip route replace default via 172.16.54.1")
    dexec(cli_dyn, "ip addr flush dev eth0 && ip route flush default || true; ip link set eth0 up")
    dexec(cli_res, "ip addr flush dev eth0 && ip route flush default || true; ip link set eth0 down && ip link set dev eth0 address 02:54:54:00:00:22 && ip link set eth0 up")

    # Edge-FRR-FW: Allow NetAuto -> Kea REST API (:8000) & Access-LAN <-> NetAuto; DROP Guest -> Kea (:8000)!
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.54.10.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.54.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 10.54.30.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.54.30.0/24 -d 172.16.54.10 -p tcp --dport 8000 -j DROP && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.54.10.0/24 -d 172.16.54.10 -p tcp --dport 8000 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth1 -o eth0 -s 172.16.54.0/24 -d 10.54.10.0/24 -p icmp -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.54.10.0/24 -d 172.16.54.0/24 -p icmp -j ACCEPT",
    )

    # Deploy ISC Kea DHCPv4 & Control Agent configs and start both daemons cleanly
    dexec(kea, "mkdir -p /etc/kea /run/kea /var/lib/kea /var/log/kea && chmod 755 /run/kea /var/lib/kea /var/log/kea")
    subprocess.run(["docker", "cp", str(CFG_DIR / "kea-dhcp4.conf"), f"{kea}:/etc/kea/kea-dhcp4.conf"], check=True)
    subprocess.run(["docker", "cp", str(CFG_DIR / "kea-ctrl-agent.conf"), f"{kea}:/etc/kea/kea-ctrl-agent.conf"], check=True)
    dexec(
        kea,
        "chmod 644 /etc/kea/kea-dhcp4.conf /etc/kea/kea-ctrl-agent.conf && "
        "kill $(pidof kea-dhcp4 kea-ctrl-agent) 2>/dev/null || true; sleep 0.3; "
        "rm -f /run/kea/kea4-ctrl-socket /var/lib/kea/kea-leases4.csv* && "
        "nohup kea-dhcp4 -c /etc/kea/kea-dhcp4.conf >/var/log/kea/dhcp4-stdout.log 2>&1 & "
        "sleep 1.2 && nohup kea-ctrl-agent -c /etc/kea/kea-ctrl-agent.conf >/var/log/kea/ca-stdout.log 2>&1 &",
    )
    time.sleep(2.0)
    print("[setup] ISC Kea DHCPv4 + Control-Agent (:8000) ready in air-gapped 3-zone lab!")


if __name__ == "__main__":
    main()
