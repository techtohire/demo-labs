#!/usr/bin/env python3
"""Provision Trippy 0.13.0, FRR eBGP (AS 65101 <-> AS 65102), iptables-nft FW, and air-gap the lab."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-trippy-multi-hop-bgp-path-diagnostics"
ROOT = Path(__file__).resolve().parent.parent
TRIPPY_URL = "https://github.com/fujiapple852/trippy/releases/download/0.13.0/trippy-0.13.0-x86_64-unknown-linux-musl.tar.gz"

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

    # Bring up OOB DHCP for package installation
    oob_if = {
        "NetMon-Trippy-Probe": "eth1",
        "R1-Access-FRR": "eth3",
        "R2-Core-FRR": "eth2",
        "App-Target-Server": "eth1",
        "WAN-Scanner": "eth1",
    }
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip link set {iface} up && udhcpc -q -i {iface} -t 5 -n >/dev/null 2>&1 || true")

    # Install tools
    dexec(cids["NetMon-Trippy-Probe"], f"apk add --no-cache curl python3 >/dev/null && curl -fsSL {TRIPPY_URL} | tar -xz -C /tmp && mv /tmp/trippy-0.13.0-x86_64-unknown-linux-musl/trip /usr/local/bin/trip && chmod +x /usr/local/bin/trip && rm -rf /tmp/trippy-*")
    dexec(cids["R1-Access-FRR"], "apk add --no-cache iptables iproute2 >/dev/null")
    dexec(cids["R2-Core-FRR"], "apk add --no-cache iproute2 tcpdump >/dev/null")
    dexec(cids["App-Target-Server"], "apk add --no-cache python3 >/dev/null")
    dexec(cids["WAN-Scanner"], "apk add --no-cache curl >/dev/null")
    print("[setup] Installed Trippy 0.13.0, iptables-nft, iproute2/tc, tcpdump, and Python3.")

    # Tear down OOB links/nodes to air-gap lab cleanly
    for name, iface in oob_if.items():
        dexec(cids[name], f"ip addr flush dev {iface} || true; ip link set {iface} down || true")
    for oob_name in ("OOB-NAT", "OOB-Switch"):
        if oob_name in nodes:
            api("DELETE", f"/projects/{pid}/nodes/{nodes[oob_name]['node_id']}")

    # Configure lab IPs & default routes
    dexec(cids["NetMon-Trippy-Probe"], "ip addr flush dev eth0; ip addr add 10.91.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.91.10.1")
    dexec(cids["R1-Access-FRR"], "ip addr flush dev eth0; ip addr add 10.91.10.1/24 dev eth0; ip link set eth0 up; ip addr flush dev eth1; ip addr add 10.91.12.1/30 dev eth1; ip link set eth1 up; ip addr flush dev eth2; ip addr add 192.0.2.1/24 dev eth2; ip link set eth2 up; ip route del default 2>/dev/null || true")
    dexec(cids["R2-Core-FRR"], "ip addr flush dev eth0; ip addr add 10.91.12.2/30 dev eth0; ip link set eth0 up; ip addr flush dev eth1; ip addr add 10.91.20.1/24 dev eth1; ip link set eth1 up; ip route del default 2>/dev/null || true; sysctl -w net.ipv4.ip_forward=1 >/dev/null")
    dexec(cids["App-Target-Server"], "ip addr flush dev eth0; ip addr add 10.91.20.20/24 dev eth0; ip link set eth0 up; ip route replace default via 10.91.20.1")
    dexec(cids["WAN-Scanner"], "ip addr flush dev eth0; ip addr add 192.0.2.50/24 dev eth0; ip link set eth0 up; ip route replace default via 192.0.2.1")

    # Copy configs & scripts (use /tmp for FRR configs since /etc/frr is a GNS3 volume)
    dcp(ROOT / "configs/r1-firewall.sh", cids["R1-Access-FRR"], "/etc/r1-firewall.sh")
    dcp(ROOT / "configs/r1-bgp.conf", cids["R1-Access-FRR"], "/tmp/r1-bgp.conf")
    dcp(ROOT / "configs/r2-bgp.conf", cids["R2-Core-FRR"], "/tmp/r2-bgp.conf")
    dcp(ROOT / "configs/trippy_slo_audit.py", cids["NetMon-Trippy-Probe"], "/usr/local/bin/trippy_slo_audit.py")
    dcp(ROOT / "configs/app_server.py", cids["App-Target-Server"], "/usr/local/bin/app_server.py")

    # Start FRR bgpd directly (never restart PID 1 watchfrr) & apply configs via vtysh -b
    for name, cfg in [("R1-Access-FRR", "/tmp/r1-bgp.conf"), ("R2-Core-FRR", "/tmp/r2-bgp.conf")]:
        dexec(cids[name], f"touch /etc/frr/vtysh.conf && cp {cfg} /etc/frr/frr.conf && chown frr:frr /etc/frr/frr.conf /etc/frr/vtysh.conf && (pidof bgpd >/dev/null || /usr/lib/frr/bgpd -d -A 127.0.0.1) && sleep 1 && vtysh -b")

    # Apply R1 firewall, disable ICMP rate-limiting on routers for fast Trippy probing & launch App-Target-Server :8080
    dexec(cids["R1-Access-FRR"], "sysctl -w net.ipv4.icmp_ratelimit=0 >/dev/null 2>&1 || true; chmod +x /etc/r1-firewall.sh && /etc/r1-firewall.sh")
    dexec(cids["R2-Core-FRR"], "sysctl -w net.ipv4.icmp_ratelimit=0 >/dev/null 2>&1 || true")
    dexec(cids["NetMon-Trippy-Probe"], "chmod +x /usr/local/bin/trippy_slo_audit.py")
    dexec(cids["App-Target-Server"], "pidof python3 >/dev/null || nohup python3 /usr/local/bin/app_server.py >/tmp/app.log 2>&1 &")

    # Wait for eBGP convergence
    for _ in range(25):
        out = dexec(cids["R1-Access-FRR"], "vtysh -c 'show ip bgp summary json'")
        s = json.loads(out[out.find('{'):])
        peer = s.get("ipv4Unicast", {}).get("peers", {}).get("10.91.12.2", {})
        if peer.get("state") == "Established" and peer.get("pfxRcd", 0) >= 1:
            break
        time.sleep(1)
    print("[setup] Trippy 0.13.0 + FRR eBGP (AS 65101 <-> AS 65102) + R1 iptables-nft FW + App-Target-Server live & air-gapped!")

if __name__ == "__main__":
    main()
