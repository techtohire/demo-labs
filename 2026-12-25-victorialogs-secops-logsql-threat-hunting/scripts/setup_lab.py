#!/usr/bin/env python3
"""Provision GNS3 nodes with VictoriaLogs v1.57.0, Edge-FRR-FW perimeter rules + log shipper, and DMZ-App-GW."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-victorialogs-secops-logsql-threat-hunting"
VLOGS_VERSION = os.environ.get("VLOGS_VERSION", "1.57.0")
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CFG_DIR = BASE_DIR / "configs"


def api(path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=20) as resp:
        return json.loads(resp.read().decode())


def get_containers():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found; run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    return pid, {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed on {cid[:12]}:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.stdout.strip()


def dcp(local_path, cid, remote_path):
    subprocess.run(["docker", "cp", str(local_path), f"{cid}:{remote_path}"], check=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def main():
    pid, cids = get_containers()
    print(f"Found project {pid} containers: {list(cids.keys())}")

    # 1. Configure 3 routed subnets across Edge-FRR-FW
    dexec(
        cids["Edge-FRR-FW"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.32.30.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.32.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.32.10.1/24 dev eth2",
    )
    dexec(
        cids["Attacker-WAN"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.32.30.10/24 dev eth0; "
        "ip route replace 172.16.32.0/24 via 10.32.30.1; "
        "ip route replace 10.32.10.0/24 via 10.32.30.1",
    )
    dexec(
        cids["DMZ-App-GW"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.32.10/24 dev eth0; "
        "ip route replace default via 172.16.32.1",
    )
    dexec(
        cids["SOC-VictoriaLogs"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.32.10.10/24 dev eth0; "
        "ip route replace 172.16.32.0/24 via 10.32.10.1; "
        "ip route replace 10.32.30.0/24 via 10.32.10.1; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true",
    )
    print("[1/5] Configured 3-zone routing: WAN (10.32.30/24), DMZ (172.16.32/24), SOC (10.32.10/24)")

    # 2. Download official VictoriaLogs v1.57.0 static Linux binary via OOB-NAT
    soc_cid = cids["SOC-VictoriaLogs"]
    has_vl = dexec(soc_cid, "test -x /usr/local/bin/victoria-logs-prod && echo yes || echo no")
    if has_vl != "yes":
        print(f"[2/5] Installing curl & downloading VictoriaLogs v{VLOGS_VERSION} via OOB-NAT...")
        dexec(
            soc_cid,
            f"apk add --no-cache curl ca-certificates >/dev/null && "
            f"mkdir -p /tmp/vdl /var/lib/victoria-logs && "
            f"curl -fsSL https://github.com/VictoriaMetrics/VictoriaLogs/releases/download/v{VLOGS_VERSION}/victoria-logs-linux-amd64-v{VLOGS_VERSION}.tar.gz "
            f"| tar -xz -C /tmp/vdl && "
            f"mv /tmp/vdl/victoria-logs-prod /usr/local/bin/victoria-logs-prod && "
            f"chmod +x /usr/local/bin/victoria-logs-prod && rm -rf /tmp/vdl",
        )
    else:
        dexec(soc_cid, "mkdir -p /var/lib/victoria-logs")

    # Shut down temporary OOB-NAT immediately for 100% air-gapped SOC operation!
    dexec(soc_cid, "ip link set eth1 down")

    # Start fresh VictoriaLogs database instance
    dexec(soc_cid, "(killall victoria-logs-prod 2>/dev/null || true); rm -rf /var/lib/victoria-logs/*")
    dstart(
        soc_cid,
        "/usr/local/bin/victoria-logs-prod -storageDataPath=/var/lib/victoria-logs -httpListenAddr=:9428 >/tmp/vlogs.log 2>&1",
    )
    time.sleep(2)
    ver = dexec(soc_cid, "/usr/local/bin/victoria-logs-prod -version 2>&1 | head -n 1")
    health = dexec(soc_cid, "curl -fsS http://127.0.0.1:9428/health")
    print(f"[2/5] VictoriaLogs ready: {ver} | health={health} | OOB-eth1=down")

    # 3. Configure Edge-FRR-FW perimeter firewall (block WAN -> SOC :9428 & shadow DMZ :8444) + log shipper
    fw_cid = cids["Edge-FRR-FW"]
    dexec(
        fw_cid,
        "iptables-nft -F FORWARD; iptables-nft -Z FORWARD; iptables-nft -P FORWARD ACCEPT; "
        "iptables-nft -A FORWARD -s 10.32.30.0/24 -d 10.32.10.0/24 -p tcp -j DROP; "
        "iptables-nft -A FORWARD -s 10.32.30.0/24 -d 172.16.32.10 -p tcp --dport 8444 -j DROP",
    )
    dcp(CFG_DIR / "fw_log_shipper.py", fw_cid, "/usr/local/bin/fw_log_shipper.py")
    dexec(fw_cid, "killall python3 2>/dev/null || true")
    dstart(fw_cid, "python3 /usr/local/bin/fw_log_shipper.py >/tmp/fw_ship.log 2>&1")
    print("[3/5] Edge-FRR-FW perimeter rules (block WAN->SOC & shadow :8444) & log shipper started")

    # 4. Deploy DMZ-App-GW (:8080) with live JSONL streaming to VictoriaLogs
    dmz_cid = cids["DMZ-App-GW"]
    dcp(CFG_DIR / "dmz_app_gw.py", dmz_cid, "/usr/local/bin/dmz_app_gw.py")
    dexec(dmz_cid, "killall python3 2>/dev/null || true")
    dstart(dmz_cid, "python3 /usr/local/bin/dmz_app_gw.py >/tmp/dmz_gw.log 2>&1")
    time.sleep(1.5)
    print("[4/5] DMZ-App-GW (:8080) live with structured JSONL streaming -> 10.32.10.10:9428")

    # 5. Confirm DMZ health check via Python stdlib from Attacker-WAN
    h = dexec(
        cids["Attacker-WAN"],
        "python3 -c 'import urllib.request; print(urllib.request.urlopen(\"http://172.16.32.10:8080/health\", timeout=3).read().decode())'",
    )
    print(f"[5/5] DMZ-App-GW reachable from WAN: {h}")


if __name__ == "__main__":
    main()
