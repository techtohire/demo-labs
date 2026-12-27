#!/usr/bin/env python3
"""
Deploys Prometheus v3.17.0 + Blackbox Exporter v0.30.0 on SOC-Prometheus, OSPF Area 0
on Core-FRR & Branch-FRR, DMZ-App HTTP :8080/health, and Branch-Host. Shuts down OOB-NAT.
"""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-prometheus-blackbox-secops-monitoring")
PROM_VER = os.environ.get("PROM_VERSION", "3.17.0")
BB_VER = os.environ.get("BLACKBOX_VERSION", "0.30.0")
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


def get_project_nodes():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    return pid, {n["name"]: n for n in nodes}


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, input=None if detach else input_bytes, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{p.stderr.decode(errors='ignore')}")
    return p.stdout.decode(errors="ignore")


def main():
    pid, nodes = get_project_nodes()
    print(f"[INFO] Deploying Prometheus + Blackbox Exporter SecOps lab ({pid})", flush=True)

    # 1. Configure Core-FRR & Branch-FRR OSPF Area 0
    for rname, cfile in (("Core-FRR", "core-frr.conf"), ("Branch-FRR", "branch-frr.conf")):
        rn = nodes[rname]
        dexec(rn, "sed -i 's/^ospfd=no/ospfd=yes/' /etc/frr/daemons")
        dexec(rn, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / cfile).read_bytes())
        api("POST", f"/projects/{pid}/nodes/{rn['node_id']}/stop", {})
        time.sleep(1.5)
        api("POST", f"/projects/{pid}/nodes/{rn['node_id']}/start", {})
        time.sleep(3)
    _, nodes = get_project_nodes()
    for rname in ("Core-FRR", "Branch-FRR"):
        dexec(nodes[rname], "sysctl -w net.ipv4.ip_forward=1 >/dev/null")

    # 2. Configure DMZ-App & Branch-Host
    dmz_py = """
from http.server import BaseHTTPRequestHandler, HTTPServer
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        b = b'{"status":"healthy","service":"dmz-app"}'
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
HTTPServer(("0.0.0.0", 8080), H).serve_forever()
"""
    dexec(nodes["DMZ-App"], "cat > /opt/dmz_health.py", input_bytes=dmz_py.encode())
    dexec(nodes["DMZ-App"], "ip addr flush dev eth0 || true && ip link set eth0 up && ip addr add 172.16.160.10/24 dev eth0 && ip route replace default via 172.16.160.1 && killall python3 2>/dev/null || true")
    dexec(nodes["DMZ-App"], "python3 /opt/dmz_health.py >/dev/null 2>&1", detach=True)
    dexec(nodes["Branch-Host"], "ip addr flush dev eth0 || true && ip link set eth0 up && ip addr add 172.16.161.10/24 dev eth0 && ip route replace default via 172.16.161.1")

    # 3. Install Prometheus v3.17.0 & Blackbox Exporter v0.30.0 on SOC-Prometheus via OOB eth1, then shut down eth1
    print(f"[INFO] Installing Prometheus v{PROM_VER} & Blackbox Exporter v{BB_VER} on SOC-Prometheus ...", flush=True)
    prom = nodes["SOC-Prometheus"]
    dexec(prom, f"""
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl ca-certificates tar tcpdump python3
        mkdir -p /etc/prometheus /var/lib/prometheus /tmp/prom-inst
        if [ ! -x /usr/local/bin/prometheus ]; then
            cd /tmp/prom-inst
            curl -fsSL -o prom.tgz "https://github.com/prometheus/prometheus/releases/download/v{PROM_VER}/prometheus-{PROM_VER}.linux-amd64.tar.gz"
            tar -xzf prom.tgz
            install -m 755 prometheus-{PROM_VER}.linux-amd64/prometheus /usr/local/bin/prometheus
            install -m 755 prometheus-{PROM_VER}.linux-amd64/promtool /usr/local/bin/promtool
        fi
        if [ ! -x /usr/local/bin/blackbox_exporter ]; then
            cd /tmp/prom-inst
            curl -fsSL -o bb.tgz "https://github.com/prometheus/blackbox_exporter/releases/download/v{BB_VER}/blackbox_exporter-{BB_VER}.linux-amd64.tar.gz"
            tar -xzf bb.tgz
            install -m 755 blackbox_exporter-{BB_VER}.linux-amd64/blackbox_exporter /usr/local/bin/blackbox_exporter
        fi
        rm -rf /tmp/prom-inst
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.160.10.10/24 dev eth0
        ip route replace default via 10.160.10.1
    """)
    for fn in ("prometheus.yml", "alert_rules.yml", "blackbox.yml"):
        dexec(prom, f"cat > /etc/prometheus/{fn}", input_bytes=(CONFIGS / fn).read_bytes())
    print(dexec(prom, "/usr/local/bin/promtool check config /etc/prometheus/prometheus.yml").strip(), flush=True)
    dexec(prom, "killall prometheus blackbox_exporter 2>/dev/null || true && rm -rf /var/lib/prometheus/*")
    dexec(prom, "/usr/local/bin/blackbox_exporter --config.file=/etc/prometheus/blackbox.yml >/var/log/blackbox.log 2>&1", detach=True)
    dexec(prom, "/usr/local/bin/prometheus --config.file=/etc/prometheus/prometheus.yml --storage.tsdb.path=/var/lib/prometheus --web.listen-address=0.0.0.0:9090 >/var/log/prometheus.log 2>&1", detach=True)

    # Wait for OSPF FULL & Prometheus readiness
    for _ in range(25):
        nbr = dexec(nodes["Core-FRR"], "vtysh -c 'show ip ospf neighbor'")
        if "Full" in nbr:
            print(nbr.strip(), flush=True)
            break
        time.sleep(2)
    for _ in range(15):
        if "Prometheus Server is Ready" in dexec(prom, "curl -sf http://127.0.0.1:9090/-/ready || true", check=False):
            print("[OK] Prometheus v3.17.0 & Blackbox Exporter v0.30.0 ready!", flush=True)
            break
        time.sleep(1)


if __name__ == "__main__":
    main()
