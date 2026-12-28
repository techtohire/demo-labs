#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Grafana Alloy v1.23.0, Core-SIEM receiver, Edge-FRR-FW & DMZ-App-Sensor."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-alloy-secops-syslog-redaction-pipeline")
ALLOY_URL = os.environ.get(
    "ALLOY_URL",
    "https://github.com/grafana/alloy/releases/download/v1.23.0/alloy-linux-amd64.zip",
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
        "DMZ-App-Sensor": ("eth1", "curl iproute2", "curl"),
        "Edge-FRR-FW": ("eth3", "iptables tcpdump iproute2", "tcpdump"),
        "SOC-Alloy": ("eth1", "curl unzip gcompat iproute2", "alloy"),
        "Core-SIEM": ("eth1", "curl py3-pip iproute2", "curl"),
    }
    for name, (oob_if, pkgs, sentinel) in oob_specs.items():
        cid = cids[name]
        if dexec(cid, f"which {sentinel} >/dev/null 2>&1 && echo OK || echo MISS") != "OK":
            print(f"[setup] Provisioning {name} via temporary OOB {oob_if}...")
            dexec(cid, f"ip route flush default || true; ip link set {oob_if} up && udhcpc -i {oob_if} -q -n -t 8 >/dev/null 2>&1 || true")
            dexec(cid, "echo 'nameserver 8.8.8.8' > /etc/resolv.conf")
            dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")
            if name == "SOC-Alloy":
                dexec(cid, f"""
                    curl -sfL "{ALLOY_URL}" -o /tmp/alloy.zip
                    unzip -qo /tmp/alloy.zip -d /tmp/alloy_bin
                    mv /tmp/alloy_bin/alloy-linux-amd64 /usr/local/bin/alloy
                    chmod 755 /usr/local/bin/alloy
                    rm -rf /tmp/alloy.zip /tmp/alloy_bin
                """)
        else:
            print(f"[setup] {name} already provisioned ({sentinel} found).")

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for name, (oob_if, _, _) in oob_specs.items():
        dexec(cids[name], f"ip addr flush dev {oob_if}; ip link set {oob_if} down; ip route flush default || true")

    # Configure Edge-FRR-FW (DMZ 172.16.44.1 | SOC 10.44.10.1 | SIEM 10.44.20.1)
    dexec(cids["Edge-FRR-FW"], """
        hostname Edge-FRR-FW
        for i in eth0 eth1 eth2; do ip addr flush dev $i; ip link set $i up; done
        ip addr add 172.16.44.1/24 dev eth0
        ip addr add 10.44.10.1/24 dev eth1
        ip addr add 10.44.20.1/24 dev eth2
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        iptables-nft -F
        iptables-nft -P FORWARD DROP
        iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
        # Permit DMZ -> SOC-Alloy (:9999) and SOC-Alloy -> Core-SIEM (:9200)
        iptables-nft -A FORWARD -i eth0 -o eth1 -d 10.44.10.10 -p tcp --dport 9999 -j ACCEPT
        iptables-nft -A FORWARD -i eth1 -o eth2 -s 10.44.10.10 -d 10.44.20.10 -p tcp --dport 9200 -j ACCEPT
        # Explicit DROP direct DMZ -> Core-SIEM (:9200) bypass (prevents unredacted PII!)
        iptables-nft -A FORWARD -i eth0 -o eth2 -d 10.44.20.10 -p tcp --dport 9200 -j DROP
    """)

    dexec(cids["DMZ-App-Sensor"], """
        hostname DMZ-App-Sensor
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 172.16.44.10/24 dev eth0
        ip route replace default via 172.16.44.1 dev eth0
    """)

    dcp(CFG_DIR / "siem_receiver.py", cids["Core-SIEM"], "/usr/local/bin/siem_receiver.py")
    dexec(cids["Core-SIEM"], """
        hostname Core-SIEM
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.44.20.10/24 dev eth0
        ip route replace default via 10.44.20.1 dev eth0
        chmod 755 /usr/local/bin/siem_receiver.py
        kill $(pidof python3) 2>/dev/null || true
        nohup python3 /usr/local/bin/siem_receiver.py >/var/log/siem.log 2>&1 &
    """)

    dexec(cids["SOC-Alloy"], "mkdir -p /etc/alloy")
    dcp(CFG_DIR / "config.alloy", cids["SOC-Alloy"], "/etc/alloy/config.alloy")
    dexec(cids["SOC-Alloy"], """
        hostname SOC-Alloy
        ip addr flush dev eth0
        ip link set eth0 up
        ip addr add 10.44.10.10/24 dev eth0
        ip route replace default via 10.44.10.1 dev eth0
        kill $(pidof alloy) 2>/dev/null || true
        sleep 0.5
        nohup alloy run --server.http.listen-addr=0.0.0.0:12345 --disable-reporting /etc/alloy/config.alloy >/var/log/alloy.log 2>&1 &
    """)

    time.sleep(3)
    print("[setup] Lab provisioning complete!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[setup] ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
