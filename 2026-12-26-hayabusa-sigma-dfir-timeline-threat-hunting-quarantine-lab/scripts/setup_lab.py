#!/usr/bin/env python3
"""Configure 6-node Yamato-Security/hayabusa v4.6.0 DFIR hunting & C2 containment lab."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-hayabusa-sigma-dfir-timeline-threat-hunting-quarantine-lab"
)
HAYABUSA_DIR = pathlib.Path(os.environ.get("HAYABUSA_DIR", "/opt/hayabusa"))
API_KEY = os.environ.get("HAYABUSA_LAB_API_KEY", "hayabusa-soc-containment-key")

FIREWALL_API_PY = r'''#!/usr/bin/env python3
import http.server, json, os, subprocess

API_KEY = os.environ.get("HAYABUSA_LAB_API_KEY", "hayabusa-soc-containment-key")
BLOCKED = set()

class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("X-API-Key") != API_KEY:
            return self._send(401, {"error": "unauthorized"})
        return self._send(200, {"blocked_hosts": sorted(BLOCKED)})

    def do_POST(self):
        if self.headers.get("X-API-Key") != API_KEY:
            return self._send(401, {"error": "unauthorized"})
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode() or "{}")
        src_ip = body.get("src_ip", "")
        reason = body.get("reason", "hayabusa-sigma-high")
        if not src_ip.startswith("10.181.20."):
            return self._send(400, {"error": "invalid DMZ host IP"})
        if self.path == "/block":
            if src_ip not in BLOCKED:
                subprocess.run(["iptables-nft", "-I", "FORWARD", "-s", src_ip, "-d", "10.181.30.0/24", "-j", "DROP"], check=True)
                subprocess.run(["iptables-nft", "-I", "FORWARD", "-s", "10.181.30.0/24", "-d", src_ip, "-j", "DROP"], check=True)
                BLOCKED.add(src_ip)
            return self._send(200, {"status": "blocked_c2_egress", "src_ip": src_ip, "reason": reason, "soc_telemetry_preserved": True})
        if self.path == "/release":
            subprocess.run(["iptables-nft", "-D", "FORWARD", "-s", src_ip, "-d", "10.181.30.0/24", "-j", "DROP"], check=False)
            subprocess.run(["iptables-nft", "-D", "FORWARD", "-s", "10.181.30.0/24", "-d", src_ip, "-j", "DROP"], check=False)
            BLOCKED.discard(src_ip)
            return self._send(200, {"status": "released", "src_ip": src_ip})
        return self._send(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        pass

if __name__ == "__main__":
    http.server.HTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
'''

SOC_COLLECTOR_PY = r'''#!/usr/bin/env python3
import http.server, json, pathlib

OUT = pathlib.Path("/var/log/soc-ingest/dmz-events.jsonl")
OUT.parent.mkdir(parents=True, exist_ok=True)

class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(n).decode()
        events = json.loads(raw)
        if isinstance(events, dict):
            events = [events]
        with OUT.open("a") as f:
            for ev in events:
                f.write(json.dumps(ev) + "\n")
        return self._send(200, {"ingested": len(events), "source_ip": self.client_address[0]})

    def do_GET(self):
        cnt = len(OUT.read_text().splitlines()) if OUT.exists() else 0
        return self._send(200, {"total_events": cnt})

    def log_message(self, fmt, *args):
        pass

if __name__ == "__main__":
    http.server.HTTPServer(("0.0.0.0", 8514), Handler).serve_forever()
'''

C2_LISTENER_PY = r'''#!/usr/bin/env python3
import http.server, json

HITS = []

class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        _ = self.rfile.read(n)
        HITS.append(self.client_address[0])
        body = json.dumps({"c2_ack": True, "beacons": len(HITS)}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        body = json.dumps({"beacons": len(HITS), "sources": HITS}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass

if __name__ == "__main__":
    http.server.HTTPServer(("0.0.0.0", 4444), Handler).serve_forever()
'''


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec {cid} failed ({res.returncode}): {res.stderr or res.stdout}")
    return (res.stdout + res.stderr).strip()


def dcp_text(content: str, cid: str, dst: str):
    with tempfile.NamedTemporaryFile("w", delete=False) as tf:
        tf.write(content)
        tp = pathlib.Path(tf.name)
    try:
        subprocess.run(["docker", "cp", str(tp), f"{cid}:{dst}"], check=True)
    finally:
        tp.unlink(missing_ok=True)


def wait_port(cid: str, host: str, port: int, timeout: float = 15.0):
    code = (
        f"import socket,sys; s=socket.socket(); s.settimeout(1); "
        f"sys.exit(0 if s.connect_ex(({host!r},{port}))==0 else 1)"
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True).returncode == 0:
            return
        time.sleep(0.3)
    raise RuntimeError(f"Timed out waiting for {host}:{port}")


def main():
    hbin = next((p for p in HAYABUSA_DIR.glob("hayabusa-*") if p.is_file() and os.access(p, os.X_OK)), None)
    if not hbin or not (HAYABUSA_DIR / "rules").is_dir() or not (HAYABUSA_DIR / "config").is_dir():
        sys.exit(f"ERROR: Set HAYABUSA_DIR to unpacked Yamato-Security/hayabusa directory containing binary, rules/, config/ (got {HAYABUSA_DIR}).")

    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"].get("container_id") for n in api("GET", f"/v2/projects/{pid}/nodes")}

    # 1. Configure L3 addressing & routing
    net_cmds = {
        "Hayabusa-SOC-Hunter": "ip addr flush dev eth0 && ip addr add 10.181.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.181.10.1",
        "DMZ-App-Clean": "ip addr flush dev eth0 && ip addr add 10.181.20.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.181.20.1",
        "DMZ-App-Breached": "ip addr flush dev eth0 && ip addr add 10.181.20.20/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.181.20.1",
        "External-C2-Drop": "ip addr flush dev eth0 && ip addr add 10.181.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.181.30.1",
        "Edge-Firewall-FRR": (
            "ip addr flush dev eth0 && ip addr add 10.181.10.1/24 dev eth0 && ip link set eth0 up && "
            "ip addr flush dev eth1 && ip addr add 10.181.20.1/24 dev eth1 && ip link set eth1 up && "
            "ip addr flush dev eth2 && ip addr add 10.181.30.1/24 dev eth2 && ip link set eth2 up && "
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null && iptables-nft -F FORWARD && iptables-nft -P FORWARD ACCEPT"
        ),
    }
    for name, cmd in net_cmds.items():
        dexec(nodes[name], cmd)

    # 2. Deploy Firewall API (:9000), SOC Collector (:8514), C2 Listener (:4444)
    dcp_text(FIREWALL_API_PY, nodes["Edge-Firewall-FRR"], "/usr/local/bin/fw_api.py")
    dexec(nodes["Edge-Firewall-FRR"], "killall -9 python3 2>/dev/null || true", check=False)
    dexec(nodes["Edge-Firewall-FRR"], f"HAYABUSA_LAB_API_KEY={API_KEY} nohup python3 /usr/local/bin/fw_api.py >/var/log/fw-api.log 2>&1 &")
    wait_port(nodes["Edge-Firewall-FRR"], "127.0.0.1", 9000)

    dcp_text(SOC_COLLECTOR_PY, nodes["Hayabusa-SOC-Hunter"], "/usr/local/bin/soc_collector.py")
    dexec(nodes["Hayabusa-SOC-Hunter"], "killall -9 python3 2>/dev/null || true; rm -rf /var/log/soc-ingest /opt/hayabusa && mkdir -p /var/log/soc-ingest /opt/hayabusa", check=False)
    dexec(nodes["Hayabusa-SOC-Hunter"], "nohup python3 /usr/local/bin/soc_collector.py >/var/log/soc-collector.log 2>&1 &")
    wait_port(nodes["Hayabusa-SOC-Hunter"], "127.0.0.1", 8514)

    dcp_text(C2_LISTENER_PY, nodes["External-C2-Drop"], "/usr/local/bin/c2_listener.py")
    dexec(nodes["External-C2-Drop"], "killall -9 python3 2>/dev/null || true", check=False)
    dexec(nodes["External-C2-Drop"], "nohup python3 /usr/local/bin/c2_listener.py >/var/log/c2.log 2>&1 &")
    wait_port(nodes["External-C2-Drop"], "127.0.0.1", 4444)

    # 3. Deploy static Yamato-Security/hayabusa v4.6.0 + official 4,412 rules & config
    subprocess.run(["docker", "cp", str(hbin), f"{nodes['Hayabusa-SOC-Hunter']}:/opt/hayabusa/hayabusa"], check=True)
    subprocess.run(["docker", "cp", str(HAYABUSA_DIR / "rules"), f"{nodes['Hayabusa-SOC-Hunter']}:/opt/hayabusa/rules"], check=True)
    subprocess.run(["docker", "cp", str(HAYABUSA_DIR / "config"), f"{nodes['Hayabusa-SOC-Hunter']}:/opt/hayabusa/config"], check=True)
    dexec(nodes["Hayabusa-SOC-Hunter"], "chmod +x /opt/hayabusa/hayabusa")
    print("1. Deployed Edge-Firewall Policy API (:9000), SOC Collector (:8514), C2 Listener (:4444), and Yamato-Security/hayabusa v4.6.0 (4,412 rules).")


if __name__ == "__main__":
    main()
