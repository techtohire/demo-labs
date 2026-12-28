#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Prometheus node_exporter v1.13.1 + Textfile Collector & Air-Gapped OOB Teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-node-exporter-secops-kernel-net-telemetry")
DEMO_DIR = Path(__file__).resolve().parent.parent
CFG_DIR = DEMO_DIR / "configs"
NE_URL = "https://github.com/prometheus/node_exporter/releases/download/v1.13.1/node_exporter-1.13.1.linux-amd64.tar.gz"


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
    for name in ("WAN-LoadGen", "Edge-FRR-FW", "DMZ-Edge-Host", "SOC-Scraper"):
        wait_container(cids[name])

    wan, fw, dmz, soc = cids["WAN-LoadGen"], cids["Edge-FRR-FW"], cids["DMZ-Edge-Host"], cids["SOC-Scraper"]

    print("[setup] Provisioning WAN-LoadGen via temporary OOB eth1...")
    provision_pkgs(wan, "eth1", "curl", "curl")

    print("[setup] Provisioning Edge-FRR-FW via temporary OOB eth3...")
    provision_pkgs(fw, "eth3", "tcpdump", "iptables tcpdump")

    print("[setup] Provisioning SOC-Scraper via temporary OOB eth1...")
    provision_pkgs(soc, "eth1", "curl", "curl")

    print("[setup] Provisioning DMZ-Edge-Host (node_exporter v1.13.1 + python3) via temporary OOB eth1...")
    if subprocess.run(["docker", "exec", dmz, "sh", "-c", "command -v node_exporter >/dev/null 2>&1"]).returncode != 0:
        dexec(
            dmz,
            f"ip route flush default || true; ip link set eth1 up && udhcpc -q -n -i eth1 && "
            f"apk add --no-cache curl python3 ca-certificates && "
            f"curl -fsSL {NE_URL} -o /tmp/ne.tgz && tar -xzf /tmp/ne.tgz -C /tmp && "
            f"mv /tmp/node_exporter-1.13.1.linux-amd64/node_exporter /usr/local/bin/node_exporter && "
            f"chmod +x /usr/local/bin/node_exporter && rm -rf /tmp/ne.tgz /tmp/node_exporter-*",
        )

    print("[setup] Disabling all OOB interfaces (air-gapped verification mode)...")
    for cid, oob_if in ((wan, "eth1"), (fw, "eth3"), (dmz, "eth1"), (soc, "eth1")):
        dexec(cid, f"ip addr flush dev {oob_if} || true; ip link set {oob_if} down || true")

    # Addressing & routing
    dexec(wan, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.48.30.10/24 dev eth0 && ip route replace default via 10.48.30.1")
    dexec(dmz, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 172.16.48.10/24 dev eth0 && ip route replace default via 172.16.48.1")
    dexec(soc, "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.48.10.10/24 dev eth0 && ip route replace default via 10.48.10.1")

    # Edge-FRR-FW: ALLOW WAN -> DMZ :8080 & ICMP, ALLOW SOC -> DMZ :9100, EXPLICIT DROP WAN -> DMZ :9100!
    dexec(
        fw,
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && "
        "ip link set eth0 up && ip addr flush dev eth0 && ip addr add 10.48.30.1/24 dev eth0 && "
        "ip link set eth1 up && ip addr flush dev eth1 && ip addr add 172.16.48.1/24 dev eth1 && "
        "ip link set eth2 up && ip addr flush dev eth2 && ip addr add 10.48.10.1/24 dev eth2 && "
        "iptables-nft -F && iptables-nft -P FORWARD DROP && "
        "iptables-nft -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.48.30.0/24 -d 172.16.48.10 -p tcp --dport 8080 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.48.30.0/24 -d 172.16.48.10 -p icmp -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth2 -o eth1 -s 10.48.10.0/24 -d 172.16.48.10 -p tcp --dport 9100 -j ACCEPT && "
        "iptables-nft -A FORWARD -i eth0 -o eth1 -s 10.48.30.0/24 -d 172.16.48.10 -p tcp --dport 9100 -j DROP",
    )

    # Deploy SecOps textfile collector script + baseline metrics + DMZ HTTP service + node_exporter v1.13.1
    subprocess.run(["docker", "cp", str(CFG_DIR / "secops_textfile_probe.py"), f"{dmz}:/usr/local/bin/secops_textfile_probe.py"], check=True)
    dexec(dmz, "python3 /usr/local/bin/secops_textfile_probe.py 14 3")
    dexec(
        dmz,
        "kill $(pidof python3) 2>/dev/null || true; sleep 0.3; "
        "nohup python3 -c \"from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\n"
        "class H(BaseHTTPRequestHandler):\n"
        "  protocol_version='HTTP/1.1'\n"
        "  def do_GET(self):\n"
        "    b=b'{\\\"status\\\":\\\"ok\\\",\\\"service\\\":\\\"dmz-edge\\\"}'\n"
        "    self.send_response(200); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)\n"
        "  def log_message(self,*a): return\n"
        "ThreadingHTTPServer(('0.0.0.0',8080),H).serve_forever()\" >/var/log/dmz-web.log 2>&1 &",
    )
    dexec(
        dmz,
        "kill $(pidof node_exporter) 2>/dev/null || true; sleep 0.3; "
        "nohup /usr/local/bin/node_exporter --web.listen-address=:9100 "
        "--collector.textfile.directory=/var/lib/node_exporter/textfile_collector >/var/log/node_exporter.log 2>&1 &",
    )
    time.sleep(2)
    print("[setup] Lab ready — Prometheus node_exporter v1.13.1 online on DMZ-Edge-Host :9100!")


if __name__ == "__main__":
    main()
