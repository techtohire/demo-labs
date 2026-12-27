#!/usr/bin/env python3
"""
Installs Grafana Loki v3.7.11 and Grafana OSS v11.5.2 (native Alpine musl) on SOC-Loki
over the live GNS3 OOB-NAT internet uplink, configures 3-zone routing on Core-FRR,
launches DMZ-App with real-time Loki Push API log shipping, and provisions the Grafana
Loki datasource and SecOps live threat monitoring dashboard.
"""
import base64
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-loki-secops-logql-alerting")
LOKI_VER = os.environ.get("LOKI_VERSION", "3.7.11")
GRAFANA_VER = os.environ.get("GRAFANA_VERSION", "11.5.2")
ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, input=None if detach else input_bytes, capture_output=True)
    out = p.stdout.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{out}\n{p.stderr.decode(errors='ignore')}")
    return out


def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}

    loki, core, dmz, wan = nodes["SOC-Loki"], nodes["Core-FRR"], nodes["DMZ-App"], nodes["WAN-Attacker"]

    # 1. Core-FRR 3-zone routing
    dexec(core, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "core-frr.conf").read_bytes())
    api("POST", f"/projects/{pid}/nodes/{core['node_id']}/stop", {})
    time.sleep(1.5)
    api("POST", f"/projects/{pid}/nodes/{core['node_id']}/start", {})
    time.sleep(3)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    core = nodes["Core-FRR"]
    dexec(core, "sysctl -w net.ipv4.ip_forward=1 >/dev/null")

    # 2. Install Grafana Loki v3.7.11 + Grafana OSS v11.5.2 on SOC-Loki keeping live OOB-NAT internet up
    print(f"[INFO] Installing Grafana Loki v{LOKI_VER} & Grafana OSS v{GRAFANA_VER} on SOC-Loki ...", flush=True)
    dexec(loki, f"""
        set -e
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl unzip ca-certificates tcpdump gcompat
        mkdir -p /etc/loki/rules/fake /var/lib/loki /tmp/loki-inst
        if [ ! -x /usr/local/bin/loki ]; then
            cd /tmp/loki-inst
            curl -fsSL -o loki.zip "https://github.com/grafana/loki/releases/download/v{LOKI_VER}/loki-linux-amd64.zip"
            unzip -qo loki.zip
            install -m 755 loki-linux-amd64 /usr/local/bin/loki
            rm -rf /tmp/loki-inst
        fi
        if [ ! -x /opt/grafana/bin/grafana ]; then
            curl -fsSL -o /tmp/grafana.tar.gz "https://dl.grafana.com/oss/release/grafana-{GRAFANA_VER}.linux-amd64-musl.tar.gz"
            mkdir -p /opt/grafana
            tar -xzf /tmp/grafana.tar.gz --strip-components=1 -C /opt/grafana
            rm -f /tmp/grafana.tar.gz
        fi
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.200.10.10/24 dev eth0
        ip route replace 172.16.200.0/24 via 10.200.10.1 dev eth0
        ip route replace 198.51.100.0/24 via 10.200.10.1 dev eth0
    """)
    dexec(loki, "cat > /etc/loki/loki-config.yml", input_bytes=(CONFIGS / "loki-config.yml").read_bytes())
    dexec(loki, "cat > /etc/loki/rules/fake/secops-alerts.yml", input_bytes=(CONFIGS / "secops-alerts.yml").read_bytes())
    dexec(loki, "killall loki grafana 2>/dev/null || true && rm -rf /var/lib/loki/*", check=False)
    dexec(loki, "/usr/local/bin/loki -config.file=/etc/loki/loki-config.yml >/var/log/loki.log 2>&1", detach=True)
    dexec(loki, "cd /opt/grafana && /opt/grafana/bin/grafana server --homepath=/opt/grafana >/var/log/grafana.log 2>&1", detach=True)

    # 3. Deploy DMZ-App with live Loki push shipper
    dexec(dmz, "cat > /opt/dmz_app_shipper.py", input_bytes=(CONFIGS / "dmz_app_shipper.py").read_bytes())
    dexec(dmz, "ip addr flush dev eth0 || true && ip link set eth0 up && ip addr add 172.16.200.10/24 dev eth0 && ip route replace default via 172.16.200.1 && killall python3 2>/dev/null || true")
    dexec(dmz, "python3 /opt/dmz_app_shipper.py >/dev/null 2>&1", detach=True)

    # 4. Install curl on WAN-Attacker keeping live OOB-NAT eth1 + routed lab eth0
    dexec(wan, """
        set -e
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 198.51.100.10/24 dev eth0
        ip route replace 172.16.200.0/24 via 198.51.100.1 dev eth0
        ip route replace 10.200.10.0/24 via 198.51.100.1 dev eth0
    """)

    # Wait for Loki /ready and Grafana /api/health
    for _ in range(30):
        rdy = dexec(loki, "curl -s http://127.0.0.1:3100/ready || true", check=False).strip()
        gh = dexec(loki, "curl -s http://127.0.0.1:3000/api/health || true", check=False).strip()
        if rdy == "ready" and '"ok"' in gh:
            break
        time.sleep(2)
    nat_ip = dexec(loki, "ip -4 -o addr show eth1 | awk '{print $4}' | cut -d/ -f1").strip()
    lver = dexec(loki, "/usr/local/bin/loki --version | head -n 1").strip()
    print(f"[OK] {lver} + Grafana OSS v{GRAFANA_VER} live at http://{nat_ip}:3000 (admin/admin)! Run scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
