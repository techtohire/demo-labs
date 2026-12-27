#!/usr/bin/env python3
"""Provision GNS3 nodes with Prometheus Alertmanager v0.35.1, amtool, Edge-FRR-FW & Dual Incident Receivers."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-alertmanager-secops-routing-inhibit-silence"
AM_VERSION = os.environ.get("ALERTMANAGER_VERSION", "0.35.1")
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

    # 1. Configure 3-zone routing across Edge-FRR-FW (block direct Sensor -> Incident-Receivers bypass!)
    dexec(
        cids["Edge-FRR-FW"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.36.30.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 10.36.10.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 172.16.36.1/24 dev eth2; "
        "iptables-nft -F FORWARD; iptables-nft -P FORWARD ACCEPT; "
        "iptables-nft -A FORWARD -s 10.36.30.0/24 -d 172.16.36.0/24 -p tcp -j DROP",
    )
    dexec(
        cids["Alert-Sensor"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.36.30.10/24 dev eth0; "
        "ip route replace 10.36.10.0/24 via 10.36.30.1; "
        "ip route replace 172.16.36.0/24 via 10.36.30.1",
    )
    dexec(
        cids["SOC-Alertmanager"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.36.10.10/24 dev eth0; "
        "ip route replace 10.36.30.0/24 via 10.36.10.1; "
        "ip route replace 172.16.36.0/24 via 10.36.10.1; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true",
    )
    dexec(
        cids["Incident-Receivers"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.36.10/24 dev eth0; "
        "ip route replace default via 172.16.36.1",
    )
    print("[1/5] Configured 3-zone routing & enforced Sensor -> Receivers direct bypass DROP")

    # 2. Download official Prometheus Alertmanager v0.35.1 (alertmanager + amtool) via OOB-NAT
    am_cid = cids["SOC-Alertmanager"]
    has_am = dexec(am_cid, "test -x /usr/local/bin/alertmanager && echo yes || echo no")
    if has_am != "yes":
        print(f"[2/5] Installing curl & downloading Alertmanager v{AM_VERSION} via OOB-NAT...")
        dexec(
            am_cid,
            f"apk add --no-cache curl ca-certificates >/dev/null && "
            f"mkdir -p /tmp/amdl /etc/alertmanager /var/lib/alertmanager && "
            f"curl -fsSL https://github.com/prometheus/alertmanager/releases/download/v{AM_VERSION}/alertmanager-{AM_VERSION}.linux-amd64.tar.gz "
            f"| tar -xz -C /tmp/amdl && "
            f"mv /tmp/amdl/alertmanager-{AM_VERSION}.linux-amd64/alertmanager /usr/local/bin/alertmanager && "
            f"mv /tmp/amdl/alertmanager-{AM_VERSION}.linux-amd64/amtool /usr/local/bin/amtool && "
            f"chmod +x /usr/local/bin/alertmanager /usr/local/bin/amtool && rm -rf /tmp/amdl",
        )
    else:
        dexec(am_cid, "mkdir -p /etc/alertmanager /var/lib/alertmanager")

    # Disable temporary OOB-NAT immediately for 100% air-gapped SecOps!
    dexec(am_cid, "ip link set eth1 down")

    # 3. Deploy alertmanager.yml, validate with amtool, and start clean Alertmanager instance
    dcp(CFG_DIR / "alertmanager.yml", am_cid, "/etc/alertmanager/alertmanager.yml")
    chk = dexec(am_cid, "/usr/local/bin/amtool check-config /etc/alertmanager/alertmanager.yml 2>&1")
    dexec(am_cid, "(killall alertmanager 2>/dev/null || true); rm -rf /var/lib/alertmanager/*")
    dstart(
        am_cid,
        "/usr/local/bin/alertmanager --config.file=/etc/alertmanager/alertmanager.yml "
        "--storage.path=/var/lib/alertmanager --web.listen-address=:9093 --cluster.listen-address='' >/tmp/am.log 2>&1",
    )

    # 4. Deploy dual Incident Webhook Receivers (:9101 P0 Pager & :9102 Triage Queue)
    rx_cid = cids["Incident-Receivers"]
    dcp(CFG_DIR / "incident_receivers.py", rx_cid, "/usr/local/bin/incident_receivers.py")
    dexec(rx_cid, "(killall python3 2>/dev/null || true); rm -f /tmp/p0_webhooks.jsonl /tmp/triage_webhooks.jsonl")
    dstart(rx_cid, "python3 /usr/local/bin/incident_receivers.py >/tmp/rx.log 2>&1")
    time.sleep(2.0)

    ver = dexec(am_cid, "/usr/local/bin/alertmanager --version 2>&1 | head -n 1")
    ready = dexec(am_cid, "curl -fsS http://127.0.0.1:9093/-/ready")
    print(f"[2/5] Alertmanager ready: {ver} | ready={ready} | OOB-eth1=down")
    print(f"[3/5] amtool check-config: {chk.splitlines()[-1]}")
    print("[4/5] Dual Incident Receivers up: P0 Pager (:9101) & Triage Queue (:9102)")
    print("[5/5] Setup complete — ready for scripts/verify.py")


if __name__ == "__main__":
    main()
