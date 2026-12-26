#!/usr/bin/env python3
"""
Deploys and configures all nodes in the Vector SecOps Telemetry Pipeline GNS3 lab:
- WAN-Attacker (198.51.100.10/24)
- Edge-IOSv (Cisco IOSv 15.9.3-M12 QEMU — OSPF Area 0, Extended ACL WAN-IN + UDP/514 syslog)
- Core-FRR (FRR OSPF Area 0 Backbone Router)
- DMZ-App (172.16.120.10/24 — Python HTTP API :8080 shipping JSON logs over TCP/5514)
- SOC-Vector (10.120.30.10/24 — Vector v0.64.0 VRL pipeline: parse, filter, redact PII, route alerts)
- SOC-SIEM (10.120.40.10/24 — SIEM HTTP Webhook Collector :8080/alerts)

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
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-vector-secops-telemetry-pipeline")
VECTOR_VERSION = os.environ.get("VECTOR_VERSION", "0.64.0")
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
    args = ["docker", "exec"]
    if detach:
        args.append("-d")
    else:
        args.append("-i")
    args.extend([cid, "sh", "-c", cmd])
    p = subprocess.run(args, input=None if detach else input_bytes, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(
            f"[{node['name']}] cmd failed ({p.returncode}): {cmd}\n"
            f"STDOUT: {p.stdout.decode(errors='ignore')}\n"
            f"STDERR: {p.stderr.decode(errors='ignore')}"
        )
    return p.stdout.decode(errors="ignore")


def configure_iosv_console(port: int, cfg_text: str):
    """Configures Cisco IOSv over GNS3 telnet console cleanly."""
    print(f"[IOSv] Connecting to Edge-IOSv telnet console on 127.0.0.1:{port} ...")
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

    def send(line: str, wait: float = 0.55):
        s.sendall((line + "\r\n").encode())
        return read_all(wait)

    ready = False
    deadline = time.time() + 180
    while time.time() < deadline:
        s.sendall(b"\r\n")
        out = read_all(2.0)
        if "Would you like to enter the initial configuration dialog?" in out:
            print("[IOSv] Dismissing initial configuration dialog ...")
            send("no", 4.0)
            send("", 3.0)
        elif "Press RETURN to get started" in out:
            send("", 2.0)
        elif "Router>" in out or "Router#" in out or "Edge-IOSv>" in out or "Edge-IOSv#" in out:
            ready = True
            break
    if not ready:
        s.close()
        raise RuntimeError("Timed out waiting for Edge-IOSv console prompt")

    print("[IOSv] Console ready! Pushing OSPF Area 0 + ACL WAN-IN + UDP/514 syslog config ...", flush=True)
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
    out = send("show ip interface brief", 1.0)
    print(out.strip(), flush=True)
    s.close()


def main():
    pid, nodes = get_project_nodes()
    print(f"[INFO] Deploying Vector SecOps lab on project {PROJECT_NAME} ({pid})")

    # 1. Configure Core-FRR OSPF Area 0 backbone (write daemons + frr.conf, then restart via GNS3 API)
    print("[1/6] Configuring Core-FRR OSPF Area 0 backbone ...")
    core = nodes["Core-FRR"]
    if core.get("status") != "started":
        api("POST", f"/projects/{pid}/nodes/{core['node_id']}/start", {})
        time.sleep(3)
        _, nodes = get_project_nodes()
        core = nodes["Core-FRR"]
    dexec(core, "sed -i 's/^ospfd=no/ospfd=yes/' /etc/frr/daemons")
    dexec(core, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "core-frr.conf").read_bytes())
    api("POST", f"/projects/{pid}/nodes/{core['node_id']}/stop", {})
    time.sleep(2)
    api("POST", f"/projects/{pid}/nodes/{core['node_id']}/start", {})
    time.sleep(4)
    _, nodes = get_project_nodes()
    core = nodes["Core-FRR"]
    dexec(core, "sysctl -w net.ipv4.ip_forward=1 >/dev/null")

    # 2. Configure WAN-Attacker
    print("[2/6] Configuring WAN-Attacker (198.51.100.10/24) ...")
    dexec(nodes["WAN-Attacker"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 198.51.100.10/24 dev eth0
        ip route replace default via 198.51.100.1
    """)

    # 3. Configure DMZ-App (172.16.120.10/24)
    print("[3/6] Deploying DMZ-App HTTP server & TCP/5514 JSON log shipper ...")
    dexec(nodes["DMZ-App"], "cat > /opt/dmz_app.py", input_bytes=(CONFIGS / "dmz_app.py").read_bytes())
    dexec(nodes["DMZ-App"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 172.16.120.10/24 dev eth0
        ip route replace default via 172.16.120.1
        rm -f /var/log/dmz-app.jsonl
        killall python3 2>/dev/null || true
    """)
    dexec(nodes["DMZ-App"], "python3 /opt/dmz_app.py >/var/log/dmz-app-stderr.log 2>&1", detach=True)

    # 4. Configure SOC-SIEM (10.120.40.10/24)
    print("[4/6] Deploying SOC-SIEM Webhook Collector (10.120.40.10:8080/alerts) ...")
    dexec(nodes["SOC-SIEM"], "cat > /opt/siem_receiver.py", input_bytes=(CONFIGS / "siem_receiver.py").read_bytes())
    dexec(nodes["SOC-SIEM"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.120.40.10/24 dev eth0
        ip route replace default via 10.120.40.1
        mkdir -p /var/log/siem
        rm -f /var/log/siem/received-alerts.jsonl
        killall python3 2>/dev/null || true
    """)
    dexec(nodes["SOC-SIEM"], "python3 /opt/siem_receiver.py >/var/log/siem/collector.log 2>&1", detach=True)

    # 5. Install Vector v0.64.0 static musl binary on SOC-Vector via OOB-NAT, then shut down OOB eth1
    print(f"[5/6] Installing Vector v{VECTOR_VERSION} (static musl) on SOC-Vector ...")
    vec = nodes["SOC-Vector"]
    dexec(vec, f"""
        set -e
        ip route del default 2>/dev/null || true
        ip link set eth1 up
        udhcpc -i eth1 -n -q -t 8 || true
        apk add --no-cache curl ca-certificates tar tcpdump python3
        mkdir -p /etc/vector /var/log/vector /tmp/vec-install
        if [ ! -x /usr/local/bin/vector ]; then
            cd /tmp/vec-install
            curl -fsSL -o vector.tar.gz "https://github.com/vectordotdev/vector/releases/download/v{VECTOR_VERSION}/vector-{VECTOR_VERSION}-x86_64-unknown-linux-musl.tar.gz"
            tar -xzf vector.tar.gz
            VBIN=$(find /tmp/vec-install -type f -name vector | head -n1)
            install -m 755 "$VBIN" /usr/local/bin/vector
            rm -rf /tmp/vec-install
        fi
        # Shut down OOB-NAT link completely so OSPF owns 100% of routing
        ip addr flush dev eth1 || true
        ip link set eth1 down || true
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 10.120.30.10/24 dev eth0
        ip route replace default via 10.120.30.1
    """)
    dexec(vec, "cat > /etc/vector/vector.yaml", input_bytes=(CONFIGS / "vector.yaml").read_bytes())
    val_out = dexec(vec, "/usr/local/bin/vector --version && /usr/local/bin/vector validate --no-environment /etc/vector/vector.yaml")
    print(val_out.strip())
    dexec(vec, "rm -f /var/log/vector/*.jsonl && killall vector 2>/dev/null || true")
    dexec(vec, "/usr/local/bin/vector --config /etc/vector/vector.yaml >/var/log/vector/vector-daemon.log 2>&1", detach=True)

    # 6. Configure Edge-IOSv over QEMU telnet console
    print("[6/6] Configuring Edge-IOSv (Cisco IOSv 15.9.3-M12 QEMU) ...")
    configure_iosv_console(nodes["Edge-IOSv"]["console"], (CONFIGS / "edge-iosv.cfg").read_text())

    # Wait for OSPF Area 0 FULL adjacency between Edge-IOSv and Core-FRR
    print("[INFO] Waiting for OSPF Area 0 FULL adjacency between Edge-IOSv & Core-FRR ...")
    for _ in range(35):
        nbr = dexec(nodes["Core-FRR"], "vtysh -c 'show ip ospf neighbor'")
        if "Full" in nbr:
            print(nbr.strip())
            break
        time.sleep(2)
    else:
        raise RuntimeError("OSPF adjacency between Edge-IOSv and Core-FRR did not reach FULL")

    print("[OK] Deployment complete! Run python3 scripts/verify.py next.")


if __name__ == "__main__":
    main()
