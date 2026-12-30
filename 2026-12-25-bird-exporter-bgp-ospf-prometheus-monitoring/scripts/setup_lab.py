#!/usr/bin/env python3
"""Provision BIRD 2.0.9 + bird_exporter v1.7.3 + FRR eBGP/OSPF + firewall and tear down OOB NAT."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-bird-exporter-bgp-ospf-prometheus-monitoring"
ROOT = Path(__file__).resolve().parent.parent

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3}/v2{path}", data=data, headers={"Content-Type": "application/json"} if data else {}, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else None

def dexec(cid, cmd):
    subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=True)

def dcp(src, cid, dst):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)

def main():
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    api("POST", f"/projects/{pid}/nodes/start", {})
    time.sleep(3.0)

    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    cids = {k: v["properties"]["container_id"] for k, v in nodes.items() if "container_id" in v.get("properties", {})}
    print("[setup] Started nodes:", {k: v[:12] for k, v in cids.items()})

    # OOB internet bootstrap
    for name, oob_if in [("BIRD-Edge", "eth3"), ("FRR-Core", "eth1"), ("NetOps-Monitor", "eth1"), ("WAN-Probe", "eth1")]:
        dexec(cids[name], f"ip link set {oob_if} up && udhcpc -i {oob_if} -q -n >/dev/null 2>&1 || true")

    dexec(cids["NetOps-Monitor"], "apk add --no-cache curl python3 >/dev/null")
    dexec(cids["WAN-Probe"], "apk add --no-cache curl >/dev/null")
    dexec(cids["BIRD-Edge"], (
        "apk add --no-cache bird curl tar iptables tcpdump >/dev/null && "
        "curl -fsSL https://github.com/czerwonk/bird_exporter/releases/download/v1.7.3/bird_exporter_1.7.3_linux_amd64.tar.gz | tar -xz -C /usr/local/bin bird_exporter && "
        "chmod +x /usr/local/bin/bird_exporter && bird --version && /usr/local/bin/bird_exporter -version"
    ))

    # Tear down OOB interfaces & delete NAT/switch
    dexec(cids["BIRD-Edge"], "ip addr flush dev eth3; ip link set eth3 down; ip route del default 2>/dev/null || true")
    for name in ("FRR-Core", "NetOps-Monitor", "WAN-Probe"):
        dexec(cids[name], "ip addr flush dev eth1; ip link set eth1 down; ip route del default 2>/dev/null || true")
    for n in api("GET", f"/projects/{pid}/nodes"):
        if n["node_type"] in ("nat", "ethernet_switch"):
            api("DELETE", f"/projects/{pid}/nodes/{n['node_id']}")

    # Configure lab IPs
    dexec(cids["BIRD-Edge"], (
        "ip addr flush dev eth0; ip addr add 10.105.12.1/30 dev eth0; ip link set eth0 up; "
        "ip addr flush dev eth1; ip addr add 172.16.105.1/24 dev eth1; ip link set eth1 up; "
        "ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up; "
        "ip addr add 10.255.105.1/32 dev lo 2>/dev/null || true"
    ))
    dexec(cids["FRR-Core"], (
        "ip addr flush dev eth0; ip addr add 10.105.12.2/30 dev eth0; ip link set eth0 up; "
        "ip addr add 10.255.105.2/32 dev lo 2>/dev/null || true; "
        "ip link add dummy0 type dummy 2>/dev/null || true; ip addr replace 10.205.20.1/24 dev dummy0; ip link set dummy0 up"
    ))
    dexec(cids["NetOps-Monitor"], "ip addr flush dev eth0; ip addr add 172.16.105.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.105.1")
    dexec(cids["WAN-Probe"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    # Configure & start BIRD 2 on BIRD-Edge
    dcp(ROOT / "configs/bird-edge.conf", cids["BIRD-Edge"], "/tmp/bird-edge.conf")
    dexec(cids["BIRD-Edge"], "mkdir -p /run/bird /etc/bird && cp /tmp/bird-edge.conf /etc/bird/bird.conf && chmod 644 /etc/bird/bird.conf && (birdc -s /run/bird/bird.ctl configure 2>/dev/null || bird -c /etc/bird/bird.conf -s /run/bird/bird.ctl)")

    # Configure FRR bgpd + ospfd on FRR-Core
    dcp(ROOT / "configs/frr-core.conf", cids["FRR-Core"], "/tmp/frr-core.conf")
    dexec(cids["FRR-Core"], (
        "cp /tmp/frr-core.conf /etc/frr/frr.conf && chown frr:frr /etc/frr/frr.conf && "
        "(pidof zebra >/dev/null || /usr/lib/frr/zebra -d -A 127.0.0.1) && "
        "(pidof bgpd >/dev/null || /usr/lib/frr/bgpd -d -A 127.0.0.1) && "
        "(pidof ospfd >/dev/null || /usr/lib/frr/ospfd -d -A 127.0.0.1) && "
        "sleep 1 && vtysh -b"
    ))

    # Apply firewall & start bird_exporter v1.7.3 on BIRD-Edge
    dcp(ROOT / "configs/bird-edge-iptables.sh", cids["BIRD-Edge"], "/usr/local/bin/bird-edge-iptables.sh")
    dexec(cids["BIRD-Edge"], "chmod +x /usr/local/bin/bird-edge-iptables.sh && /usr/local/bin/bird-edge-iptables.sh")
    subprocess.run([
        "docker", "exec", "-d", cids["BIRD-Edge"],
        "/usr/local/bin/bird_exporter", "-bird.v2", "-bird.socket", "/run/bird/bird.ctl",
        "-format.new=true", "-web.listen-address", ":9324"
    ], check=True)

    # Wait for eBGP & OSPF convergence
    time.sleep(8.0)
    print("[setup] Provisioning complete — BIRD 2.0.9 + FRR eBGP/OSPF + bird_exporter v1.7.3 live on :9324")

if __name__ == "__main__":
    main()
