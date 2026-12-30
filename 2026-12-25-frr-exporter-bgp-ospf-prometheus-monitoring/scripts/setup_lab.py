#!/usr/bin/env python3
"""Provision frr_exporter v1.12.0, FRR eBGP + OSPF Area 0, iptables-nft lockdown & air-gap the lab."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-frr-exporter-bgp-ospf-prometheus-monitoring"
ROOT = Path(__file__).resolve().parent.parent
EXPORTER_URL = "https://github.com/tynany/frr_exporter/releases/download/v1.12.0/frr_exporter-1.12.0.linux-amd64.tar.gz"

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

    oob_if = {"NetMon-Scraper": "eth1", "R1-Edge-FRR": "eth3", "R2-Peer-FRR": "eth1", "WAN-Scanner": "eth1"}
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -i {iface} -t 5 -n >/dev/null 2>&1 || true")

    dexec(cids["R1-Edge-FRR"], f"apk add --no-cache curl iptables tcpdump >/dev/null && curl -fsSL {EXPORTER_URL} | tar -xz -C /tmp && mv /tmp/frr_exporter-1.12.0.linux-amd64/frr_exporter /usr/local/bin/frr_exporter && chmod +x /usr/local/bin/frr_exporter && rm -rf /tmp/frr_exporter-*")
    dexec(cids["NetMon-Scraper"], "apk add --no-cache curl >/dev/null")
    dexec(cids["WAN-Scanner"], "apk add --no-cache curl >/dev/null")
    print("[setup] Installed frr_exporter v1.12.0, iptables-nft, tcpdump & curl cleanly.")

    # Air-gap lab
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} || true; ip link set {iface} down || true")
    for oob_name in ("OOB-NAT", "OOB-Switch"):
        if oob_name in nodes:
            api("DELETE", f"/projects/{pid}/nodes/{nodes[oob_name]['node_id']}")

    # Configure lab interfaces
    dexec(cids["NetMon-Scraper"], "ip addr flush dev eth0; ip addr add 10.92.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.92.10.1")
    dexec(cids["R1-Edge-FRR"], "ip addr flush dev eth0; ip addr add 10.92.10.1/24 dev eth0; ip link set eth0 up; ip addr flush dev eth1; ip addr add 10.92.12.1/30 dev eth1; ip link set eth1 up; ip addr flush dev eth2; ip addr add 192.0.2.1/24 dev eth2; ip link set eth2 up; ip addr add 10.255.92.1/32 dev lo 2>/dev/null || true; ip route del default 2>/dev/null || true")
    dexec(cids["R2-Peer-FRR"], "ip addr flush dev eth0; ip addr add 10.92.12.2/30 dev eth0; ip link set eth0 up; ip addr add 10.255.92.2/32 dev lo 2>/dev/null || true; ip addr add 198.51.100.1/24 dev lo 2>/dev/null || true; ip route del default 2>/dev/null || true; sysctl -w net.ipv4.ip_forward=1 >/dev/null")
    dexec(cids["WAN-Scanner"], "ip addr flush dev eth0; ip addr add 192.0.2.50/24 dev eth0; ip link set eth0 up; ip route replace default via 192.0.2.1")

    dcp(ROOT / "configs/r1-firewall.sh", cids["R1-Edge-FRR"], "/etc/r1-firewall.sh")
    dcp(ROOT / "configs/r1-frr.conf", cids["R1-Edge-FRR"], "/tmp/r1-frr.conf")
    dcp(ROOT / "configs/r2-frr.conf", cids["R2-Peer-FRR"], "/tmp/r2-frr.conf")

    for name, cfg in [("R1-Edge-FRR", "/tmp/r1-frr.conf"), ("R2-Peer-FRR", "/tmp/r2-frr.conf")]:
        dexec(cids[name], f"touch /etc/frr/vtysh.conf && cp {cfg} /etc/frr/frr.conf && chown frr:frr /etc/frr/frr.conf /etc/frr/vtysh.conf && (pidof bgpd >/dev/null || /usr/lib/frr/bgpd -d -A 127.0.0.1) && (pidof ospfd >/dev/null || /usr/lib/frr/ospfd -d -A 127.0.0.1) && sleep 1 && vtysh -b")

    dexec(cids["R1-Edge-FRR"], "chmod +x /etc/r1-firewall.sh && /etc/r1-firewall.sh")
    subprocess.run(["docker", "exec", "-d", cids["R1-Edge-FRR"], "/usr/local/bin/frr_exporter", "--web.listen-address=:9342", "--collector.bgp", "--collector.ospf", "--collector.bgp.advertised-prefixes", "--frr.vtysh"], check=True)

    # Wait for eBGP + OSPF Full convergence
    for _ in range(30):
        out = dexec(cids["R1-Edge-FRR"], "vtysh -c 'show ip bgp summary json'")
        ospf = dexec(cids["R1-Edge-FRR"], "vtysh -c 'show ip ospf neighbor'")
        if "{" in out and "Full" in ospf:
            s = json.loads(out[out.find("{"):])
            peer = s.get("ipv4Unicast", {}).get("peers", {}).get("10.92.12.2", {})
            if peer.get("state") == "Established" and peer.get("pfxRcd", 0) >= 2:
                print(f"[setup] eBGP Established (pfxRcd={peer.get('pfxRcd')}) + OSPF Full + frr_exporter :9342 live!")
                break
        time.sleep(1)

if __name__ == "__main__":
    main()
