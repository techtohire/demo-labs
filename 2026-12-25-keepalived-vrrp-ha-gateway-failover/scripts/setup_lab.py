#!/usr/bin/env python3
"""scripts/setup_lab.py — Starts GNS3 nodes, installs Keepalived/tools via temp OOB NAT,
pushes configs, configures L3/SNAT/VRRP, and shuts down all OOB interfaces for air-gapped testing.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-keepalived-vrrp-ha-gateway-failover")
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


def get_containers(pid: str) -> dict:
    nodes = api("GET", f"/v2/projects/{pid}/nodes")
    out = {}
    for n in nodes:
        cid = n.get("properties", {}).get("container_id")
        if cid:
            out[n["name"]] = cid
    return out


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
    print(f"[setup] Starting all nodes in {PROJECT_NAME} ({pid})...")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(4)

    cids = get_containers(pid)
    for req_node in ["LAN-Host", "GW-Primary", "GW-Backup", "Upstream-App"]:
        if req_node not in cids:
            raise RuntimeError(f"Container missing for node {req_node}")

    # Step 1: Temporary DHCP on OOB interface to install Alpine packages (idempotent)
    oob_map = {
        "LAN-Host": ("eth1", "curl iproute2", "curl"),
        "GW-Primary": ("eth2", "keepalived tcpdump curl iptables iproute2", "keepalived"),
        "GW-Backup": ("eth2", "keepalived tcpdump curl iptables iproute2", "keepalived"),
        "Upstream-App": ("eth1", "python3 curl iproute2", "python3"),
    }
    for name, (oob_if, pkgs, sentinel) in oob_map.items():
        cid = cids[name]
        if dexec(cid, f"which {sentinel} >/dev/null 2>&1 && echo OK || echo MISS") != "OK":
            print(f"[setup] Provisioning packages on {name} via temporary OOB {oob_if}...")
            dexec(cid, f"ip link set {oob_if} up && udhcpc -i {oob_if} -q -n -t 8 >/dev/null 2>&1 || true")
            dexec(cid, "echo 'nameserver 8.8.8.8' > /etc/resolv.conf")
            dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")
        else:
            print(f"[setup] Packages already present on {name} ({sentinel} found).")

    # Step 2: Shut down ALL OOB interfaces so the lab runs 100% air-gapped inside GNS3
    print("[setup] Disabling all OOB interfaces for strict air-gapped lab verification...")
    for name, (oob_if, _, _) in oob_map.items():
        dexec(cids[name], f"ip addr flush dev {oob_if}; ip link set {oob_if} down; ip route flush default || true")

    # Step 3: Configure LAN-Host (10.38.10.10/24 -> default gw 10.38.10.1 VRRP VIP)
    print("[setup] Configuring LAN-Host (10.38.10.10/24, gw 10.38.10.1)...")
    dexec(cids["LAN-Host"], """
        hostname LAN-Host
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.38.10.10/24 dev eth0
        ip route replace default via 10.38.10.1 dev eth0
    """)

    # Step 4: Configure Upstream-App (172.16.38.10/24, HTTP :8080/whoami)
    print("[setup] Configuring Upstream-App (172.16.38.10/24, HTTP :8080)...")
    dcp(CFG_DIR / "upstream_app.py", cids["Upstream-App"], "/usr/local/bin/upstream_app.py")
    dexec(cids["Upstream-App"], """
        hostname Upstream-App
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 172.16.38.10/24 dev eth0
        chmod 755 /usr/local/bin/upstream_app.py
        kill $(pidof python3) 2>/dev/null || true
        nohup python3 /usr/local/bin/upstream_app.py >/var/log/upstream_app.log 2>&1 &
    """)

    # Step 5: Configure GW-Primary & GW-Backup (L3 + SNAT + Keepalived VRRP)
    gw_specs = [
        ("GW-Primary", "10.38.10.2/24", "172.16.38.2/24", "172.16.38.2", "keepalived-primary.conf", True),
        ("GW-Backup", "10.38.10.3/24", "172.16.38.3/24", "172.16.38.3", "keepalived-backup.conf", False),
    ]
    for name, lan_ip, wan_ip, snat_ip, ka_conf, is_primary in gw_specs:
        cid = cids[name]
        print(f"[setup] Configuring {name} (LAN {lan_ip}, WAN {wan_ip}, SNAT {snat_ip})...")
        dexec(cid, "mkdir -p /etc/keepalived /usr/local/bin")
        dcp(CFG_DIR / ka_conf, cid, "/etc/keepalived/keepalived.conf")
        dcp(CFG_DIR / "vrrp_notify.sh", cid, "/usr/local/bin/vrrp_notify.sh")
        if is_primary:
            dcp(CFG_DIR / "chk_uplink.sh", cid, "/usr/local/bin/chk_uplink.sh")
        dexec(cid, f"""
            hostname {name}
            ip addr flush dev eth0
            ip addr flush dev eth1
            ip link set eth0 up
            ip link set eth1 up
            ip addr add {lan_ip} dev eth0
            ip addr add {wan_ip} dev eth1
            ip route replace 224.0.0.0/4 dev eth0
            sysctl -w net.ipv4.ip_forward=1 >/dev/null
            sysctl -w net.ipv4.ip_nonlocal_bind=1 >/dev/null
            iptables-nft -t nat -F
            iptables-nft -t nat -A POSTROUTING -o eth1 -s 10.38.10.0/24 -j SNAT --to-source {snat_ip}
            chown root:root /usr/local/bin/vrrp_notify.sh
            chmod 755 /usr/local/bin/vrrp_notify.sh
            [ -f /usr/local/bin/chk_uplink.sh ] && chown root:root /usr/local/bin/chk_uplink.sh && chmod 755 /usr/local/bin/chk_uplink.sh || true
            touch /tmp/gw_healthy
            rm -f /var/log/vrrp-state.log /var/log/keepalived.log
            kill $(pidof keepalived) 2>/dev/null || true
            sleep 1.5
            kill -9 $(pidof keepalived) 2>/dev/null || true
            rm -f /run/keepalived.pid /run/vrrp.pid /var/run/keepalived.pid /var/run/vrrp.pid
            nohup keepalived -n -l -D -f /etc/keepalived/keepalived.conf >/var/log/keepalived.log 2>&1 &
        """)

    print("[setup] Waiting 5s for VRRP election to stabilize...")
    time.sleep(5)
    print("[setup] Lab provisioning complete!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[setup] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
