#!/usr/bin/env python3
"""
Deploys and configures all nodes in the AdGuard Home Enterprise DNS Firewall & Sinkhole GNS3 lab:
- Edge-FRR (OSPF Area 0 + Anti-Bypass nftables DNS Guard)
- AdGuard-DNS (AdGuard Home v1.0.3 static Linux amd64 binary + threat-intel rules + internal rewrites)
- Corp-Client (172.16.130.10/24 pointing DNS to 10.130.20.53)
- Upstream-DNS (198.51.100.53/24 authoritative RFC 1035 responder)
- WAN-IOSv (Cisco IOSv 15.9.3-M12 QEMU OSPF Area 0)

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
"""
import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-adguardhome-dns-firewall-sinkhole")
ADGUARD_VERSION = os.environ.get("ADGUARD_VERSION", "1.0.3")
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
        raise RuntimeError(
            f"[{node['name']}] failed ({p.returncode}): {cmd}\n"
            f"STDOUT: {p.stdout.decode(errors='ignore')}\nSTDERR: {p.stderr.decode(errors='ignore')}"
        )
    return p.stdout.decode(errors="ignore")


def configure_iosv_console(port: int, cfg_text: str):
    print(f"[IOSv] Connecting to WAN-IOSv telnet console on 127.0.0.1:{port} ...", flush=True)
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.settimeout(2.0)

    def read_all(wait=1.0):
        time.sleep(wait)
        buf = b""
        while True:
            try:
                chunk = s.recv(4096)
                if not chunk:
                    break
                buf += chunk
            except socket.timeout:
                break
        return buf.decode(errors="ignore")

    def send(line: str, wait: float = 0.25):
        s.sendall((line + "\r\n").encode())
        return read_all(wait)

    ready = False
    deadline = time.time() + 180
    while time.time() < deadline:
        s.sendall(b"\r\n")
        out = read_all(2.0)
        if "Would you like to enter the initial configuration dialog?" in out:
            print("[IOSv] Dismissing initial configuration dialog ...", flush=True)
            send("no", 4.0)
            send("", 3.0)
        elif "Press RETURN to get started" in out:
            send("", 2.0)
        elif "Router>" in out or "Router#" in out or "WAN-IOSv>" in out or "WAN-IOSv#" in out:
            ready = True
            break
    if not ready:
        s.close()
        raise RuntimeError("Timed out waiting for WAN-IOSv console prompt")

    print("[IOSv] Console ready! Pushing OSPF Area 0 configuration ...", flush=True)
    s.settimeout(0.4)
    send("enable", 0.5)
    send("terminal length 0", 0.3)
    send("configure terminal", 0.4)
    for raw_line in cfg_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("!"):
            continue
        send(line, 0.2)
    send("end", 0.6)
    s.settimeout(2.0)
    send("write memory", 2.5)
    print(send("show ip interface brief", 1.0).strip(), flush=True)
    s.close()


def main():
    pid, nodes = get_project_nodes()
    print(f"[INFO] Deploying AdGuard Home DNS Firewall lab on project {PROJECT_NAME} ({pid})", flush=True)

    # 1. Install nftables + tcpdump on Edge-FRR via OOB eth3, configure FRR OSPF, restart cleanly
    print("[1/5] Installing nftables/tcpdump & configuring Edge-FRR OSPF Area 0 ...", flush=True)
    edge = nodes["Edge-FRR"]
    dexec(edge, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth3 up
        udhcpc -i eth3 -n -q -t 8 || true
        apk add --no-cache nftables tcpdump python3
        sed -i 's/^ospfd=no/ospfd=yes/' /etc/frr/daemons
    """)
    dexec(edge, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "edge-frr.conf").read_bytes())
    dexec(edge, "cat > /etc/nftables-dns-guard.conf", input_bytes=(CONFIGS / "edge-frr-nftables.conf").read_bytes())
    api("POST", f"/projects/{pid}/nodes/{edge['node_id']}/stop", {})
    time.sleep(2)
    api("POST", f"/projects/{pid}/nodes/{edge['node_id']}/start", {})
    time.sleep(4)
    _, nodes = get_project_nodes()
    edge = nodes["Edge-FRR"]
    dexec(edge, """
        set -e
        ip addr flush dev eth3 || true
        ip link set eth3 down || true
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        nft delete table inet dns_guard 2>/dev/null || true
        nft -f /etc/nftables-dns-guard.conf
    """)

    # 2. Configure Corp-Client & Upstream-DNS
    print("[2/5] Configuring Corp-Client (172.16.130.10/24) & Upstream-DNS (198.51.100.53/24) ...", flush=True)
    dexec(nodes["Corp-Client"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 172.16.130.10/24 dev eth0
        ip route replace default via 172.16.130.1
        printf "nameserver 10.130.20.53\\n" > /etc/resolv.conf
    """)
    dexec(nodes["Upstream-DNS"], "cat > /opt/upstream_dns.py", input_bytes=(CONFIGS / "upstream_dns.py").read_bytes())
    dexec(nodes["Upstream-DNS"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 198.51.100.53/24 dev eth0
        ip route replace default via 198.51.100.1
        rm -f /var/log/upstream-dns.jsonl
        killall python3 2>/dev/null || true
    """)
    dexec(nodes["Upstream-DNS"], "python3 /opt/upstream_dns.py >/var/log/upstream-dns.err 2>&1", detach=True)

    # 3. Install AdGuard Home v1.0.3 static Linux amd64 binary on AdGuard-DNS via OOB eth1, then shut down eth1
    print(f"[3/5] Installing AdGuard Home v{ADGUARD_VERSION} on AdGuard-DNS ...", flush=True)
    adg = nodes["AdGuard-DNS"]
    dexec(adg, f"""
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl ca-certificates tar python3
        mkdir -p /etc/adguardhome /var/lib/adguardhome /tmp/adg-install
        if [ ! -x /usr/local/bin/AdGuardHome ]; then
            cd /tmp/adg-install
            curl -fsSL -o adg.tar.gz "https://github.com/AdguardTeam/AdGuardHome/releases/download/v{ADGUARD_VERSION}/AdGuardHome_linux_amd64.tar.gz"
            tar -xzf adg.tar.gz
            install -m 755 AdGuardHome/AdGuardHome /usr/local/bin/AdGuardHome
            rm -rf /tmp/adg-install
        fi
        # Shut down OOB-NAT link completely so OSPF owns 100% of routing
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.130.20.53/24 dev eth0
        ip route replace default via 10.130.20.1
    """)
    dexec(adg, "cat > /etc/adguardhome/AdGuardHome.yaml", input_bytes=(CONFIGS / "AdGuardHome.yaml").read_bytes())
    dexec(adg, "killall AdGuardHome 2>/dev/null || true && rm -rf /var/lib/adguardhome/data")
    dexec(
        adg,
        "/usr/local/bin/AdGuardHome --no-check-update -c /etc/adguardhome/AdGuardHome.yaml -w /var/lib/adguardhome >/var/log/adguardhome.log 2>&1",
        detach=True,
    )
    # Wait for AdGuard Home REST API :3000 readiness
    for _ in range(20):
        out = dexec(adg, "curl -sf http://127.0.0.1:3000/control/status || true", check=False)
        if '"running":true' in out.replace(" ", ""):
            print("  [OK] AdGuard Home status:", out.strip(), flush=True)
            break
        time.sleep(1)
    else:
        log = dexec(adg, "cat /var/log/adguardhome.log", check=False)
        raise RuntimeError(f"AdGuard Home failed to start:\n{log}")

    # 4. Configure WAN-IOSv over QEMU telnet console
    print("[4/5] Configuring WAN-IOSv (Cisco IOSv 15.9.3-M12 QEMU) ...", flush=True)
    configure_iosv_console(nodes["WAN-IOSv"]["console"], (CONFIGS / "wan-iosv.cfg").read_text())

    # 5. Wait for OSPF Area 0 FULL adjacency between Edge-FRR and WAN-IOSv
    print("[5/5] Waiting for OSPF Area 0 FULL adjacency between Edge-FRR & WAN-IOSv ...", flush=True)
    for _ in range(35):
        nbr = dexec(nodes["Edge-FRR"], "vtysh -c 'show ip ospf neighbor'")
        if "Full" in nbr:
            print(nbr.strip(), flush=True)
            break
        time.sleep(2)
    else:
        raise RuntimeError("OSPF adjacency between Edge-FRR and WAN-IOSv did not reach FULL")

    print("[OK] Deployment complete! Run python3 scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
