#!/usr/bin/env python3
"""Provision FRR eBGP, iperf3, tc tbf/netem, firewall, and tear down OOB NAT."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-iperf3-bgp-qos-tbf-shaping-monitoring"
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
    time.sleep(3.5)

    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    cids = {k: v["properties"]["container_id"] for k, v in nodes.items() if "container_id" in v.get("properties", {})}
    print("[setup] Started nodes:", {k: v[:12] for k, v in cids.items()})

    for name, oob_if in [("NetOps-Iperf-Client", "eth1"), ("R1-Edge", "eth3"), ("R2-Core", "eth2"), ("Prod-Iperf-Server", "eth1"), ("WAN-Flood", "eth1")]:
        dexec(cids[name], f"ip link set {oob_if} up && udhcpc -i {oob_if} -q -n >/dev/null 2>&1 || true")

    dexec(cids["NetOps-Iperf-Client"], "apk add --no-cache iperf3 >/dev/null && iperf3 --version | head -n 1")
    dexec(cids["Prod-Iperf-Server"], "apk add --no-cache iperf3 tcpdump >/dev/null")
    dexec(cids["R1-Edge"], "apk add --no-cache iptables iproute2-tc >/dev/null")
    dexec(cids["WAN-Flood"], "apk add --no-cache iperf3 >/dev/null")

    for name, oob_if in [("NetOps-Iperf-Client", "eth1"), ("R1-Edge", "eth3"), ("R2-Core", "eth2"), ("Prod-Iperf-Server", "eth1"), ("WAN-Flood", "eth1")]:
        dexec(cids[name], f"ip addr flush dev {oob_if} && ip link set {oob_if} down && ip route del default 2>/dev/null || true")
    for n in api("GET", f"/projects/{pid}/nodes"):
        if n["node_type"] in ("nat", "ethernet_switch"):
            api("DELETE", f"/projects/{pid}/nodes/{n['node_id']}")

    dexec(cids["NetOps-Iperf-Client"], "ip addr flush dev eth0; ip addr add 10.115.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.115.10.1")
    dexec(cids["R1-Edge"], (
        "ip addr flush dev eth0; ip addr add 10.115.10.1/24 dev eth0; ip link set eth0 up; "
        "ip addr flush dev eth1; ip addr add 10.115.12.1/30 dev eth1; ip link set eth1 up; "
        "ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up"
    ))
    dexec(cids["R2-Core"], (
        "ip addr flush dev eth0; ip addr add 10.115.12.2/30 dev eth0; ip link set eth0 up; "
        "ip addr flush dev eth1; ip addr add 172.16.115.1/24 dev eth1; ip link set eth1 up; "
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null"
    ))
    dexec(cids["Prod-Iperf-Server"], "ip addr flush dev eth0; ip addr add 172.16.115.20/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.115.1")
    dexec(cids["WAN-Flood"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    for name, cfg in [("R1-Edge", "r1-frr.conf"), ("R2-Core", "r2-frr.conf")]:
        dcp(ROOT / "configs" / cfg, cids[name], f"/tmp/{cfg}")
        dexec(cids[name], (
            f"cp /tmp/{cfg} /etc/frr/frr.conf && chown frr:frr /etc/frr/frr.conf && "
            "(pidof zebra >/dev/null || /usr/lib/frr/zebra -d -A 127.0.0.1) && "
            "(pidof bgpd >/dev/null || /usr/lib/frr/bgpd -d -A 127.0.0.1) && sleep 1 && vtysh -b"
        ))

    dcp(ROOT / "configs/r1-iptables.sh", cids["R1-Edge"], "/usr/local/bin/r1-iptables.sh")
    dexec(cids["R1-Edge"], "chmod +x /usr/local/bin/r1-iptables.sh && /usr/local/bin/r1-iptables.sh")
    subprocess.run(["docker", "exec", "-d", cids["Prod-Iperf-Server"], "iperf3", "-s"], check=True)
    time.sleep(6.0)
    print("[setup] Provisioning complete — FRR eBGP + iperf3 server live on 172.16.115.20:5201!")

if __name__ == "__main__":
    main()
