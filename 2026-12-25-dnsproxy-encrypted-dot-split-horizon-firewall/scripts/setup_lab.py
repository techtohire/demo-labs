#!/usr/bin/env python3
"""Provision IPs, AdguardTeam/dnsproxy v0.87.1 (DoT client + DoT server), TLS certs, and firewall."""
import json, os, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-dnsproxy-encrypted-dot-split-horizon-firewall"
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

    for name, oob_if in [("Corp-Client", "eth1"), ("Edge-FRR-FW", "eth3"), ("DNSProxy-Edge", "eth1"), ("Upstream-DoT-Resolver", "eth1")]:
        dexec(cids[name], f"ip link set {oob_if} up && udhcpc -i {oob_if} -q -n >/dev/null 2>&1 || true")

    dexec(cids["Corp-Client"], "apk add --no-cache bind-tools python3 >/dev/null")
    dexec(cids["Edge-FRR-FW"], "apk add --no-cache iptables >/dev/null")
    install_dnsproxy = (
        "apk add --no-cache curl tar python3 openssl tcpdump >/dev/null && "
        "curl -fsSL https://github.com/AdguardTeam/dnsproxy/releases/download/v0.87.1/dnsproxy-linux-amd64-v0.87.1.tar.gz | tar -xz -C /tmp && "
        "mv /tmp/linux-amd64/dnsproxy /usr/local/bin/dnsproxy && chmod +x /usr/local/bin/dnsproxy && rm -rf /tmp/linux-amd64 && dnsproxy --version"
    )
    dexec(cids["DNSProxy-Edge"], install_dnsproxy)
    dexec(cids["Upstream-DoT-Resolver"], install_dnsproxy)

    # Tear down OOB NAT completely
    for name, oob_if in [("Corp-Client", "eth1"), ("Edge-FRR-FW", "eth3"), ("DNSProxy-Edge", "eth1"), ("Upstream-DoT-Resolver", "eth1")]:
        dexec(cids[name], f"ip addr flush dev {oob_if} && ip link set {oob_if} down && ip route del default 2>/dev/null || true")
    for n in api("GET", f"/projects/{pid}/nodes"):
        if n["node_type"] in ("nat", "ethernet_switch"):
            api("DELETE", f"/projects/{pid}/nodes/{n['node_id']}")

    # Configure lab IPs
    dexec(cids["Corp-Client"], "ip addr flush dev eth0; ip addr add 10.107.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.107.10.1")
    dexec(cids["Edge-FRR-FW"], (
        "ip addr flush dev eth0; ip addr add 10.107.10.1/24 dev eth0; ip link set eth0 up; "
        "ip addr flush dev eth1; ip addr add 172.16.107.1/24 dev eth1; ip link set eth1 up; "
        "ip addr flush dev eth2; ip addr add 198.51.100.1/24 dev eth2; ip link set eth2 up"
    ))
    dexec(cids["DNSProxy-Edge"], "ip addr flush dev eth0; ip addr add 172.16.107.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.107.1")
    dexec(cids["Upstream-DoT-Resolver"], "ip addr flush dev eth0; ip addr add 198.51.100.20/24 dev eth0; ip link set eth0 up; ip route replace default via 198.51.100.1")

    # Firewall rules
    dcp(ROOT / "configs/edge-fw-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-fw-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-fw-iptables.sh && /usr/local/bin/edge-fw-iptables.sh")

    # Deploy local authoritative DNS responders
    dcp(ROOT / "configs/auth_dns_responder.py", cids["DNSProxy-Edge"], "/usr/local/bin/auth_dns_responder.py")
    dcp(ROOT / "configs/auth_dns_responder.py", cids["Upstream-DoT-Resolver"], "/usr/local/bin/auth_dns_responder.py")

    # Upstream-DoT-Resolver: generate self-signed TLS cert + start local auth DNS + dnsproxy DoT server on :853
    dexec(cids["Upstream-DoT-Resolver"], (
        "mkdir -p /etc/dnsproxy && "
        "openssl req -x509 -newkey rsa:2048 -nodes -keyout /etc/dnsproxy/dot.key -out /etc/dnsproxy/dot.crt -days 30 "
        "-subj '/CN=dot.wan.example' -addext 'subjectAltName=IP:198.51.100.20,DNS:dot.wan.example' >/dev/null 2>&1"
    ))
    subprocess.run(["docker", "exec", "-d", cids["Upstream-DoT-Resolver"], "python3", "/usr/local/bin/auth_dns_responder.py", "app.wan.example=198.51.100.77", "api.wan.example=198.51.100.88"], check=True)
    subprocess.run([
        "docker", "exec", "-d", cids["Upstream-DoT-Resolver"],
        "/usr/local/bin/dnsproxy", "-l", "198.51.100.20", "-p", "0",
        "--tls-port=853", "--tls-crt=/etc/dnsproxy/dot.crt", "--tls-key=/etc/dnsproxy/dot.key",
        "-u", "127.0.0.1:5353"
    ], check=True)

    # DNSProxy-Edge: local internal responder for corp.internal + dnsproxy forwarding to DoT :853 & split-horizon corp.internal
    subprocess.run(["docker", "exec", "-d", cids["DNSProxy-Edge"], "python3", "/usr/local/bin/auth_dns_responder.py", "bgp-core.corp.internal=10.107.99.1"], check=True)
    subprocess.run([
        "docker", "exec", "-d", cids["DNSProxy-Edge"],
        "/usr/local/bin/dnsproxy", "-l", "172.16.107.10", "-p", "53",
        "-u", "tls://198.51.100.20:853",
        "-u", "[/corp.internal/]127.0.0.1:5353",
        "--insecure", "--cache", "--refuse-any"
    ], check=True)

    time.sleep(2.0)
    print("[setup] Provisioning complete — AdguardTeam dnsproxy v0.87.1 DoT (:853) + Split-Horizon live on 172.16.107.10:53")

if __name__ == "__main__":
    main()
