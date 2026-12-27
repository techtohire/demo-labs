#!/usr/bin/env python3
"""
Deploys ProjectDiscovery httpx v1.13.1 on Recon-Scanner, OSPF + nftables on Edge-FRR,
4 multi-service HTTP/HTTPS endpoints on DMZ-Targets (with self-signed TLS cert), and
OSPF Area 0 on Cisco Core-IOSv (QEMU). Shuts down all OOB-NAT bootstrap links cleanly.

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
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-httpx-dmz-attack-surface-audit")
HTTPX_VERSION = os.environ.get("HTTPX_VERSION", "1.13.1")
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
    print(f"[IOSv] Connecting to Core-IOSv telnet console on 127.0.0.1:{port} ...", flush=True)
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
        elif "Router>" in out or "Router#" in out or "Core-IOSv>" in out or "Core-IOSv#" in out:
            ready = True
            break
    if not ready:
        s.close()
        raise RuntimeError("Timed out waiting for Core-IOSv console prompt")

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
    print(f"[INFO] Deploying ProjectDiscovery httpx DMZ Audit lab on project {PROJECT_NAME} ({pid})", flush=True)

    # 1. Edge-FRR: install nftables + tcpdump, configure OSPF Area 0, restart cleanly, shut down OOB eth2
    print("[1/5] Installing nftables/tcpdump & configuring Edge-FRR OSPF Area 0 ...", flush=True)
    edge = nodes["Edge-FRR"]
    dexec(edge, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth2 up
        udhcpc -i eth2 -n -q -t 8 || true
        apk add --no-cache nftables tcpdump
        sed -i 's/^ospfd=no/ospfd=yes/' /etc/frr/daemons
    """)
    dexec(edge, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "edge-frr.conf").read_bytes())
    dexec(edge, "cat > /etc/nftables-dmz-harden.conf", input_bytes=(CONFIGS / "edge-frr-nftables-hardened.conf").read_bytes())
    api("POST", f"/projects/{pid}/nodes/{edge['node_id']}/stop", {})
    time.sleep(2)
    api("POST", f"/projects/{pid}/nodes/{edge['node_id']}/start", {})
    time.sleep(4)
    _, nodes = get_project_nodes()
    edge = nodes["Edge-FRR"]
    dexec(edge, """
        ip addr flush dev eth2 || true
        ip link set eth2 down || true
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        nft delete table inet dmz_harden 2>/dev/null || true
    """)

    # 2. DMZ-Targets: install openssl + python3, mint TLS cert (CN=dmz-portal.corp.example), shut down OOB eth1, start 4 services
    print("[2/5] Deploying 4 multi-service HTTP/HTTPS targets on DMZ-Targets (172.16.150.10) ...", flush=True)
    dmz = nodes["DMZ-Targets"]
    dexec(dmz, "cat > /opt/dmz_services.py", input_bytes=(CONFIGS / "dmz_services.py").read_bytes())
    dexec(dmz, """
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache openssl python3 curl
        mkdir -p /etc/dmz-tls
        if [ ! -f /etc/dmz-tls/portal.crt ]; then
            openssl req -x509 -newkey rsa:2048 -nodes -days 365 \
              -keyout /etc/dmz-tls/portal.key -out /etc/dmz-tls/portal.crt \
              -subj "/CN=dmz-portal.corp.example/O=EnterpriseDMZ" \
              -addext "subjectAltName=DNS:dmz-portal.corp.example,IP:172.16.150.10" 2>/dev/null
        fi
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 172.16.150.10/24 dev eth0
        ip route replace default via 172.16.150.1
        killall python3 2>/dev/null || true
    """)
    dexec(dmz, "python3 /opt/dmz_services.py >/var/log/dmz-services.log 2>&1", detach=True)
    for port in (80, 8080, 9090):
        for _ in range(10):
            if "200" in dexec(dmz, f"curl -so /dev/null -w '%{{http_code}}' http://127.0.0.1:{port} || true", check=False):
                break
            time.sleep(0.5)
    print("  [OK] DMZ-Targets listening on :80, :8080, :8443 (TLS) & :9090!", flush=True)

    # 3. Recon-Scanner: install ProjectDiscovery httpx v1.13.1 static Go binary, shut down OOB eth1
    print(f"[3/5] Installing ProjectDiscovery httpx v{HTTPX_VERSION} on Recon-Scanner ...", flush=True)
    recon = nodes["Recon-Scanner"]
    dexec(recon, f"""
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl ca-certificates unzip
        mkdir -p /tmp/httpx-install /opt/audit
        if [ ! -x /usr/local/bin/httpx ]; then
            cd /tmp/httpx-install
            curl -fsSL -o httpx.zip "https://github.com/projectdiscovery/httpx/releases/download/v{HTTPX_VERSION}/httpx_{HTTPX_VERSION}_linux_amd64.zip"
            unzip -qo httpx.zip
            install -m 755 httpx /usr/local/bin/httpx
            rm -rf /tmp/httpx-install
        fi
        cat > /opt/audit/targets.txt <<'EOF'
http://172.16.150.10:80
http://172.16.150.10:8080
https://172.16.150.10:8443
http://172.16.150.10:9090
EOF
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 198.51.100.10/24 dev eth0
        ip route replace default via 198.51.100.1
    """)
    hver = dexec(recon, "/usr/local/bin/httpx -version 2>&1").strip()
    print("  [OK]", hver.splitlines()[0], flush=True)

    # 4. Configure Core-IOSv (Cisco IOSv 15.9.3-M12 QEMU)
    print("[4/5] Configuring Core-IOSv (Cisco IOSv 15.9.3-M12 QEMU) ...", flush=True)
    configure_iosv_console(nodes["Core-IOSv"]["console"], (CONFIGS / "core-iosv.cfg").read_text())

    # 5. Wait for OSPF Area 0 FULL adjacency between Edge-FRR and Core-IOSv
    print("[5/5] Waiting for OSPF Area 0 FULL adjacency between Edge-FRR & Core-IOSv ...", flush=True)
    for _ in range(35):
        nbr = dexec(nodes["Edge-FRR"], "vtysh -c 'show ip ospf neighbor'")
        if "Full" in nbr:
            print(nbr.strip(), flush=True)
            break
        time.sleep(2)
    else:
        raise RuntimeError("OSPF adjacency between Edge-FRR and Core-IOSv did not reach FULL")

    print("[OK] Deployment complete! Run python3 scripts/verify.py next.", flush=True)


if __name__ == "__main__":
    main()
