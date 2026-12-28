#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions ExaBGP 5.0.15 on Anycast-Edge-A/B, FRR bgpd on Core-FRR-Router,
and Anycast VIP 198.51.100.42/32 on both edges, then shuts DOWN all OOB links for air-gapped testing.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-exabgp-programmatic-bgp-anycast-failover")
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
        "Client-Host": ("eth1", "curl iproute2", "curl"),
        "Core-FRR-Router": ("eth2", "tcpdump iproute2", "tcpdump"),
        "Anycast-Edge-A": ("eth1", "py3-pip curl iproute2", "exabgp"),
        "Anycast-Edge-B": ("eth1", "py3-pip curl iproute2", "exabgp"),
    }
    for name, (oob_if, pkgs, sentinel) in oob_specs.items():
        cid = cids[name]
        if dexec(cid, f"which {sentinel} >/dev/null 2>&1 && echo OK || echo MISS") != "OK":
            print(f"[setup] Provisioning {name} via temporary OOB {oob_if}...")
            dexec(cid, f"ip route flush default || true; ip link set {oob_if} up && udhcpc -i {oob_if} -q -n -t 8 >/dev/null 2>&1 || true")
            dexec(cid, "echo 'nameserver 8.8.8.8' > /etc/resolv.conf")
            dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")
            if sentinel == "exabgp":
                dexec(cid, "pip3 install --no-cache-dir exabgp >/dev/null")
        else:
            print(f"[setup] {name} already provisioned ({sentinel} found).")

    print("[setup] Disabling all OOB interfaces for strict air-gapped verification...")
    for name, (oob_if, _, _) in oob_specs.items():
        dexec(cids[name], f"ip addr flush dev {oob_if}; ip link set {oob_if} down; ip route flush default || true")

    # Configure Client-Host (10.42.10.10/24 -> default gw 10.42.10.1)
    dexec(cids["Client-Host"], """
        hostname Client-Host
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.42.10.10/24 dev eth0
        ip route replace default via 10.42.10.1 dev eth0
    """)

    # Configure Core-FRR-Router (NEVER run frrinit.sh restart — start bgpd cleanly!)
    print("[setup] Configuring Core-FRR-Router (AS 65420, eBGP peers .10 & .20)...")
    dcp(CFG_DIR / "frr-core.conf", cids["Core-FRR-Router"], "/tmp/core-bgp.conf")
    dexec(cids["Core-FRR-Router"], """
        hostname Core-FRR-Router
        for i in eth0 eth1; do ip addr flush dev $i; ip link set $i up; done
        ip addr add 10.42.10.1/24 dev eth0
        ip addr add 172.16.42.1/24 dev eth1
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        pidof bgpd >/dev/null 2>&1 || /usr/lib/frr/bgpd -d -A 127.0.0.1
        sleep 1
        vtysh < /tmp/core-bgp.conf >/dev/null
    """)

    # Configure Anycast-Edge-A (Primary, dynamic ExaBGP health watchdog!)
    print("[setup] Configuring Anycast-Edge-A (AS 65421, VIP 198.51.100.42/32 + ExaBGP Watchdog)...")
    dexec(cids["Anycast-Edge-A"], "mkdir -p /etc/exabgp /usr/local/bin")
    dcp(CFG_DIR / "exabgp-edge-a.conf", cids["Anycast-Edge-A"], "/etc/exabgp/exabgp.conf")
    dcp(CFG_DIR / "anycast_watchdog.py", cids["Anycast-Edge-A"], "/usr/local/bin/anycast_watchdog.py")
    dcp(CFG_DIR / "anycast_app.py", cids["Anycast-Edge-A"], "/usr/local/bin/anycast_app.py")
    dexec(cids["Anycast-Edge-A"], """
        hostname Anycast-Edge-A
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 172.16.42.10/24 dev eth0
        ip addr replace 198.51.100.42/32 dev lo
        ip route replace default via 172.16.42.1 dev eth0
        chmod 755 /usr/local/bin/anycast_watchdog.py /usr/local/bin/anycast_app.py
        touch /tmp/edge_healthy
        rm -f /var/log/exabgp.log /tmp/anycast-watchdog.log
        kill $(pidof python3) 2>/dev/null || true
        sleep 0.5
        EDGE_NAME=Anycast-Edge-A EDGE_IP=172.16.42.10 nohup python3 /usr/local/bin/anycast_app.py >/var/log/anycast_app.log 2>&1 &
        sleep 1
        EXABGP_DAEMON_USER=root EXABGP_API_ACK=false EXABGP_LOG_DESTINATION=/var/log/exabgp.log \
            nohup exabgp server /etc/exabgp/exabgp.conf >/var/log/exabgp-stdout.log 2>&1 &
    """)

    # Configure Anycast-Edge-B (Backup, AS-Path prepended [65422 65422])
    print("[setup] Configuring Anycast-Edge-B (AS 65422, VIP 198.51.100.42/32 + Prepended ExaBGP)...")
    dexec(cids["Anycast-Edge-B"], "mkdir -p /etc/exabgp /usr/local/bin")
    dcp(CFG_DIR / "exabgp-edge-b.conf", cids["Anycast-Edge-B"], "/etc/exabgp/exabgp.conf")
    dcp(CFG_DIR / "anycast_app.py", cids["Anycast-Edge-B"], "/usr/local/bin/anycast_app.py")
    dexec(cids["Anycast-Edge-B"], """
        hostname Anycast-Edge-B
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 172.16.42.20/24 dev eth0
        ip addr replace 198.51.100.42/32 dev lo
        ip route replace default via 172.16.42.1 dev eth0
        chmod 755 /usr/local/bin/anycast_app.py
        touch /tmp/edge_healthy
        rm -f /var/log/exabgp.log
        kill $(pidof python3) 2>/dev/null || true
        sleep 0.5
        EDGE_NAME=Anycast-Edge-B EDGE_IP=172.16.42.20 nohup python3 /usr/local/bin/anycast_app.py >/var/log/anycast_app.log 2>&1 &
        sleep 1
        EXABGP_DAEMON_USER=root EXABGP_API_ACK=false EXABGP_LOG_DESTINATION=/var/log/exabgp.log \
            nohup exabgp server /etc/exabgp/exabgp.conf >/var/log/exabgp-stdout.log 2>&1 &
    """)

    print("[setup] Waiting 7s for dual eBGP sessions & Anycast announcements to converge...")
    time.sleep(7)
    print("[setup] Lab provisioning complete!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[setup] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
