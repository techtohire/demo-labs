#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Blackbox Exporter v0.30.0, DMZ-API, Core-DB & Edge-FRR-FW."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-blackbox-exporter-secops-synthetic-probing")
BB_URL = os.environ.get(
    "BLACKBOX_URL",
    "https://github.com/prometheus/blackbox_exporter/releases/download/v0.30.0/blackbox_exporter-0.30.0.linux-amd64.tar.gz",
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
        "SOC-Blackbox": ("eth1", "curl tar iproute2", "blackbox_exporter"),
        "Edge-FRR-FW": ("eth3", "iptables tcpdump iproute2", "tcpdump"),
        "DMZ-API": ("eth1", "python3 curl iproute2", "curl"),
        "Core-DB": ("eth1", "curl iproute2", "curl"),
    }
    for name, (oob_if, pkgs, sentinel) in oob_specs.items():
        cid = cids[name]
        if dexec(cid, f"which {sentinel} >/dev/null 2>&1 && echo OK || echo MISS") != "OK":
            print(f"[setup] Provisioning {name} via temporary OOB {oob_if}...")
            dexec(cid, f"ip route flush default || true; ip link set {oob_if} up && udhcpc -i {oob_if} -q -n -t 8 >/dev/null 2>&1 || true")
            dexec(cid, "echo 'nameserver 8.8.8.8' > /etc/resolv.conf")
            dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")
            if name == "SOC-Blackbox":
                dexec(cid, f"""
                    curl -sfL "{BB_URL}" -o /tmp/bb.tar.gz
                    tar -xzf /tmp/bb.tar.gz -C /tmp
                    mv /tmp/blackbox_exporter-0.30.0.linux-amd64/blackbox_exporter /usr/local/bin/blackbox_exporter
                    chmod 755 /usr/local/bin/blackbox_exporter
                    rm -rf /tmp/bb.tar.gz /tmp/blackbox_exporter-*
                """)
        else:
            print(f"[setup] {name} already provisioned ({sentinel} found).")

    print("[setup] Disabling all OOB interfaces for strict air-gapped verification...")
    for name, (oob_if, _, _) in oob_specs.items():
        dexec(cids[name], f"ip addr flush dev {oob_if}; ip link set {oob_if} down; ip route flush default || true")

    print("[setup] Configuring Edge-FRR-FW (SOC .10.1 | DMZ 172.16.40.1 | Core .20.1)...")
    dexec(cids["Edge-FRR-FW"], """
        hostname Edge-FRR-FW
        for i in eth0 eth1 eth2; do ip addr flush dev $i; ip link set $i up; done
        ip addr add 10.40.10.1/24 dev eth0
        ip addr add 172.16.40.1/24 dev eth1
        ip addr add 10.40.20.1/24 dev eth2
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        iptables-nft -F
        iptables-nft -P FORWARD DROP
        iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
        # Allow SOC-Blackbox synthetic probes -> DMZ-API (HTTP :8080, TCP :8443, ICMP) & Core-DB (ICMP)
        iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.40.10.10 -d 172.16.40.10 -p tcp --dport 8080 -j ACCEPT
        iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.40.10.10 -d 172.16.40.10 -p tcp --dport 8443 -j ACCEPT
        iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.40.10.10 -d 172.16.40.10 -p icmp -j ACCEPT
        iptables-nft -A FORWARD -i eth0 -o eth2 -s 10.40.10.10 -d 10.40.20.10 -p icmp -j ACCEPT
        # Explicit DROP DMZ -> SOC-Blackbox (:9115) management scrape attempts
        iptables-nft -A FORWARD -i eth1 -o eth0 -d 10.40.10.10 -p tcp --dport 9115 -j DROP
    """)

    print("[setup] Configuring DMZ-API (172.16.40.10/24 — HTTP :8080 + TCP banner :8443)...")
    dcp(CFG_DIR / "dmz_service.py", cids["DMZ-API"], "/usr/local/bin/dmz_service.py")
    dexec(cids["DMZ-API"], """
        hostname DMZ-API
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 172.16.40.10/24 dev eth0
        ip route replace default via 172.16.40.1 dev eth0
        echo "healthy" > /tmp/dmz_mode
        chmod 755 /usr/local/bin/dmz_service.py
        kill $(pidof python3) 2>/dev/null || true
        nohup python3 /usr/local/bin/dmz_service.py >/var/log/dmz_service.log 2>&1 &
    """)

    print("[setup] Configuring Core-DB (10.40.20.10/24 — ICMP target)...")
    dexec(cids["Core-DB"], """
        hostname Core-DB
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.40.20.10/24 dev eth0
        ip route replace default via 10.40.20.1 dev eth0
    """)

    print("[setup] Configuring SOC-Blackbox (10.40.10.10/24 — Blackbox Exporter v0.30.0 :9115)...")
    dexec(cids["SOC-Blackbox"], "mkdir -p /etc/blackbox")
    dcp(CFG_DIR / "blackbox.yml", cids["SOC-Blackbox"], "/etc/blackbox/blackbox.yml")
    dexec(cids["SOC-Blackbox"], """
        hostname SOC-Blackbox
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.40.10.10/24 dev eth0
        ip route replace default via 10.40.10.1 dev eth0
        kill $(pidof blackbox_exporter) 2>/dev/null || true
        sleep 0.5
        nohup blackbox_exporter --config.file=/etc/blackbox/blackbox.yml --web.listen-address=0.0.0.0:9115 >/var/log/blackbox.log 2>&1 &
    """)

    time.sleep(2.5)
    print("[setup] Lab provisioning complete!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[setup] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
