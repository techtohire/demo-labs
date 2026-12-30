#!/usr/bin/env python3
"""Provision mr-karan/doggo v1.5.0, UDP/TCP/DoH DNS server, iptables-nft FW & air-gap."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-doggo-dns-dot-doh-network-monitoring"
ROOT = Path(__file__).resolve().parent.parent
DOGGO_URL = "https://github.com/mr-karan/doggo/releases/download/v1.5.0/doggo-linux-x86_64.tar.gz"

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3}/v2{path}", data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}

def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=True, capture_output=True, text=True).stdout

def dcp(src, cid, dst):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)

def main():
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    api("POST", f"/projects/{pid}/open")
    api("POST", f"/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    cids = {k: v["properties"]["container_id"] for k, v in nodes.items() if "container_id" in v.get("properties", {})}
    print("[setup] Started nodes:", {k: v[:12] for k, v in cids.items()})

    oob_if = {"NetMon-Doggo-Probe": "eth1", "Edge-FRR-FW": "eth3", "Core-DNS-Server": "eth1", "WAN-Spoofer": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -i {iface} -t 5 -n >/dev/null 2>&1 || true")

    dexec(cids["NetMon-Doggo-Probe"], f"apk add --no-cache curl >/dev/null && curl -fsSL {DOGGO_URL} | tar -xz -C /tmp && find /tmp -name doggo -type f -exec mv {{}} /usr/local/bin/doggo \; && chmod +x /usr/local/bin/doggo")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables >/dev/null")
    dexec(cids["Core-DNS-Server"], "apk add --no-cache python3 openssl tcpdump >/dev/null && openssl req -x509 -newkey rsa:2048 -nodes -keyout /etc/doh-key.pem -out /etc/doh-cert.pem -days 365 -subj '/CN=172.16.97.10' >/dev/null 2>&1")
    dexec(cids["WAN-Spoofer"], "apk add --no-cache curl bind-tools >/dev/null")
    print("[setup] Installed doggo v1.5.0, TLS DoH cert, iptables-nft, tcpdump & bind-tools cleanly.")

    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} || true; ip link set {iface} down || true")
    for oob_name in ("OOB-NAT", "OOB-Switch"):
        if oob_name in nodes:
            api("DELETE", f"/projects/{pid}/nodes/{nodes[oob_name]['node_id']}")

    dexec(cids["NetMon-Doggo-Probe"], "ip addr flush dev eth0; ip addr add 10.97.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.97.10.1")
    dexec(cids["Edge-FRR-FW"], "ip addr flush dev eth0; ip addr add 10.97.10.1/24 dev eth0; ip link set eth0 up; ip addr flush dev eth1; ip addr add 172.16.97.1/24 dev eth1; ip link set eth1 up; ip addr flush dev eth2; ip addr add 192.0.2.1/24 dev eth2; ip link set eth2 up; ip route del default 2>/dev/null || true")
    dexec(cids["Core-DNS-Server"], "ip addr flush dev eth0; ip addr add 172.16.97.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.97.1")
    dexec(cids["WAN-Spoofer"], "ip addr flush dev eth0; ip addr add 192.0.2.50/24 dev eth0; ip link set eth0 up; ip route replace default via 192.0.2.1")

    dcp(ROOT / "configs/edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dcp(ROOT / "configs/dns_doh_server.py", cids["Core-DNS-Server"], "/usr/local/bin/dns_doh_server.py")

    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")
    subprocess.run(["docker", "exec", "-d", cids["Core-DNS-Server"], "python3", "/usr/local/bin/dns_doh_server.py"], check=True)
    time.sleep(1.5)
    print("[setup] doggo v1.5.0 Probe + Edge-FRR-FW + UDP/TCP/DoH Core-DNS-Server live & air-gapped!")

if __name__ == "__main__":
    main()
