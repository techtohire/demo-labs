#!/usr/bin/env python3
"""Deploy Core-Router, authorized hosts, App-Server-1, SOC Webhook, and live WatchYourLAN v2.1.4.

Usage:
    GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
"""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-watchyourlan-rogue-device-secops")
WYL_APK_URL = "https://github.com/aceberg/WatchYourLAN/releases/download/2.1.4/watchyourlan_2.1.4_linux_amd64.apk"
ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api_get(path: str):
    with urllib.request.urlopen(f"{GNS3_SERVER}{path}", timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def api_post(path: str, payload=None):
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}", data=data, method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def get_nodes():
    projects = api_get("/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        raise RuntimeError(f"Project {PROJECT_NAME!r} not found. Run scripts/build_gns3_lab.py first.")
    nodes = api_get(f"/v2/projects/{proj['project_id']}/nodes")
    return proj["project_id"], {n["name"]: n for n in nodes}


def dexec(cid: str, cmd: str, check: bool = True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {cmd}\n{res.stderr}")
    return res


def dwrite(cid: str, local_path: pathlib.Path, remote_path: str):
    res = subprocess.run(
        ["docker", "exec", "-i", cid, "sh", "-c", f"cat > '{remote_path}'"],
        input=local_path.read_bytes(),
        capture_output=True,
    )
    if res.returncode != 0:
        raise RuntimeError(f"dwrite {remote_path} failed: {res.stderr.decode()}")


def main():
    pid, nodes = get_nodes()
    print(f"[+] Deploying Demo 4 to {PROJECT_NAME} ({pid})")

    # 1. Configure Core-Router (FRR L3 gateway between User-LAN 10.40.10.0/24 and Server-LAN 10.40.20.0/24)
    cr = nodes["Core-Router"]
    cid_cr = cr["properties"]["container_id"]
    print("[+] Configuring Core-Router (10.40.10.1/24 & 10.40.20.1/24)...")
    dwrite(cid_cr, CONFIGS / "Core-Router-frr.conf", "/etc/frr/frr.conf")
    dexec(cid_cr, "chown frr:frr /etc/frr/frr.conf && chmod 640 /etc/frr/frr.conf")
    api_post(f"/v2/projects/{pid}/nodes/{cr['node_id']}/stop", {})
    time.sleep(1)
    api_post(f"/v2/projects/{pid}/nodes/{cr['node_id']}/start", {})
    time.sleep(4)
    dexec(cid_cr, "sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || true")
    # Clear any old SOC PBR quarantine rules
    dexec(cid_cr, "ip rule del from 10.40.10.99/32 blackhole 2>/dev/null || true", check=False)

    # 2. Configure authorized Workstation-1 (10.40.10.11/24)
    cid_ws = nodes["Workstation-1"]["properties"]["container_id"]
    print("[+] Configuring authorized Workstation-1 (10.40.10.11/24)...")
    dexec(cid_ws, "ip addr flush dev eth0 && ip addr add 10.40.10.11/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.40.10.1")

    # 3. Configure protected App-Server-1 (10.40.20.11/24, HTTP/8000)
    cid_app = nodes["App-Server-1"]["properties"]["container_id"]
    print("[+] Configuring protected App-Server-1 (10.40.20.11/24, TCP/8000)...")
    dexec(cid_app, "ip addr flush dev eth0 && ip addr add 10.40.20.11/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.40.20.1")
    dwrite(cid_app, CONFIGS / "app-server.py", "/root/app-server.py")
    dexec(cid_app, "pkill -f '/root/app-server.py' || true", check=False)
    dexec(cid_app, "nohup python3 /root/app-server.py >/var/log/app-server.log 2>&1 &")

    # 4. Keep Rogue-Laptop initially DISCONNECTED (eth0 down) so WatchYourLAN builds clean authorized baseline first!
    cid_rogue = nodes["Rogue-Laptop"]["properties"]["container_id"]
    print("[+] Keeping Rogue-Laptop offline initially for baseline asset inventory...")
    dexec(cid_rogue, "ip addr flush dev eth0 && ip link set eth0 down", check=False)

    # 5. Configure dual-homed WYL-Sensor and install WatchYourLAN v2.1.4 + arp-scan via OOB-NAT
    cid_wyl = nodes["WYL-Sensor"]["properties"]["container_id"]
    print("[+] Configuring dual-homed WYL-Sensor (eth0=10.40.10.5/24, eth1=10.40.20.5/24)...")
    dexec(cid_wyl, "ip addr flush dev eth0 && ip addr add 10.40.10.5/24 dev eth0 && ip link set eth0 up")
    dexec(cid_wyl, "ip addr flush dev eth1 && ip addr add 10.40.20.5/24 dev eth1 && ip link set eth1 up")

    has_wyl = dexec(cid_wyl, "which watchyourlan && which arp-scan", check=False).returncode == 0
    if not has_wyl:
        print("[+] Installing arp-scan, tzdata, curl, and WatchYourLAN v2.1.4 inside WYL-Sensor...")
        dexec(cid_wyl, "ip link set eth2 up && udhcpc -i eth2 -q -n -t 8 >/dev/null")
        dexec(cid_wyl, "apk update >/dev/null && apk add --no-cache arp-scan tzdata curl ca-certificates >/dev/null")
        dexec(cid_wyl, f"curl -sSL '{WYL_APK_URL}' -o /tmp/watchyourlan.apk && apk add --no-cache --allow-untrusted /tmp/watchyourlan.apk >/dev/null && rm -f /tmp/watchyourlan.apk")
    dexec(cid_wyl, "ip route del default dev eth2 2>/dev/null || true", check=False)

    # Start SOC webhook receiver on WYL-Sensor:9900
    dwrite(cid_wyl, ROOT / "scripts" / "soc_webhook_receiver.py", "/root/soc_webhook_receiver.py")
    dexec(cid_wyl, "pkill -f '/root/soc_webhook_receiver.py' || true; rm -f /var/log/soc-webhook-alerts.jsonl", check=False)
    dexec(cid_wyl, "nohup python3 /root/soc_webhook_receiver.py >/var/log/soc-webhook.log 2>&1 &")

    # Configure & start WatchYourLAN cleanly with fresh SQLite DB
    dexec(cid_wyl, "pkill -x watchyourlan || true; rm -rf /data/WatchYourLAN && mkdir -p /data/WatchYourLAN", check=False)
    dwrite(cid_wyl, CONFIGS / "wyl-config.yaml", "/data/WatchYourLAN/config_v2.yaml")
    dexec(cid_wyl, "nohup watchyourlan -d /data/WatchYourLAN >/var/log/watchyourlan.log 2>&1 &")
    time.sleep(5)

    # Wait for first multi-interface ARP baseline scan (User-LAN + Server-LAN)
    print("[+] Waiting 12s for WatchYourLAN initial multi-segment ARP baseline scan...")
    time.sleep(12)
    api_out = dexec(cid_wyl, "curl -sS http://127.0.0.1:8840/api/all").stdout
    hosts = json.loads(api_out) if api_out.strip().startswith("[") else []
    print(f"    [OK] Baseline discovered {len(hosts)} authorized assets across eth0 & eth1:")
    for h in hosts:
        print(f"         - {h.get('IP'):15s} | MAC={h.get('Mac')} | iface={h.get('Iface')} | Known={h.get('Known')}")

    # Mark baseline authorized hosts as Known=1 via WatchYourLAN API (toggle flips Known 0 -> 1)
    for h in hosts:
        hid = h.get("ID")
        if hid is not None and h.get("Known", 0) == 0:
            dexec(cid_wyl, f"curl -sS 'http://127.0.0.1:8840/api/edit/{hid}/baseline-{h.get('IP')}/toggle' >/dev/null")
    print("[OK] Marked baseline assets as Known=1. Demo 4 is ready for rogue-device simulation!")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)
