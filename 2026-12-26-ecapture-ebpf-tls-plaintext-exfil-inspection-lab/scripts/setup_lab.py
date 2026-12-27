#!/usr/bin/env python3
"""Configure Edge-Firewall API, real TLS 1.3 HTTPS servers, and gojue/ecapture v2.12.2."""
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
    "GNS3_PROJECT", "ag-demo-ecapture-ebpf-tls-plaintext-exfil-inspection-lab"
)
ECAPTURE_BIN = pathlib.Path(os.environ.get("ECAPTURE_BIN", "/usr/local/bin/ecapture"))
API_KEY = os.environ.get("ECAPTURE_LAB_API_KEY", "ecapture-dlp-block-key")

FIREWALL_API_PY = r'''#!/usr/bin/env python3
import http.server, json, os, subprocess

API_KEY = os.environ.get("ECAPTURE_LAB_API_KEY", "ecapture-dlp-block-key")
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
        return self._send(200, {"blocked_destinations": sorted(BLOCKED)})

    def do_POST(self):
        if self.headers.get("X-API-Key") != API_KEY:
            return self._send(401, {"error": "unauthorized"})
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode() or "{}")
        dst_ip = body.get("dst_ip", "")
        reason = body.get("reason", "ecapture-tls-dlp-exfil")
        if not dst_ip.startswith("10.182.30."):
            return self._send(400, {"error": "invalid external target IP"})
        if self.path == "/block":
            if dst_ip not in BLOCKED:
                subprocess.run(["iptables-nft", "-I", "FORWARD", "-s", "10.182.10.0/24", "-d", dst_ip, "-j", "DROP"], check=True)
                subprocess.run(["iptables-nft", "-I", "FORWARD", "-s", dst_ip, "-d", "10.182.10.0/24", "-j", "DROP"], check=True)
                BLOCKED.add(dst_ip)
            return self._send(200, {"status": "blocked_tls_exfil", "dst_ip": dst_ip, "reason": reason})
        if self.path == "/release":
            subprocess.run(["iptables-nft", "-D", "FORWARD", "-s", "10.182.10.0/24", "-d", dst_ip, "-j", "DROP"], check=False)
            subprocess.run(["iptables-nft", "-D", "FORWARD", "-s", dst_ip, "-d", "10.182.10.0/24", "-j", "DROP"], check=False)
            BLOCKED.discard(dst_ip)
            return self._send(200, {"status": "released", "dst_ip": dst_ip})
        return self._send(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        pass

if __name__ == "__main__":
    http.server.HTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
'''

TLS_SERVER_PY = r'''#!/usr/bin/env python3
import http.server, json, os, ssl

ROLE = os.environ.get("TLS_ROLE", "trusted-api")
RECEIVED = []

class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        return self._send(200, {"role": ROLE, "status": "ok", "received": len(RECEIVED)})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(n).decode(errors="ignore")
        RECEIVED.append({"path": self.path, "len": len(raw)})
        return self._send(200, {"role": ROLE, "accepted": True, "count": len(RECEIVED)})

    def log_message(self, fmt, *args):
        pass

if __name__ == "__main__":
    srv = http.server.HTTPServer(("0.0.0.0", 443), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain("/etc/tls-lab/server.crt", "/etc/tls-lab/server.key")
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.serve_forever()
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
    if not ECAPTURE_BIN.exists():
        sys.exit(f"ERROR: ecapture binary not found at {ECAPTURE_BIN}. Set ECAPTURE_BIN env var.")

    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"].get("container_id") for n in api("GET", f"/v2/projects/{pid}/nodes")}

    # 1. Configure L3 interfaces & firewall
    dexec(
        nodes["Edge-Firewall-FRR"],
        "ip addr flush dev eth0 && ip addr add 10.182.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr flush dev eth1 && ip addr add 10.182.20.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr flush dev eth2 && ip addr add 10.182.30.1/24 dev eth2 && ip link set eth2 up && "
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null && iptables-nft -F FORWARD && iptables-nft -P FORWARD ACCEPT",
    )
    for name, ip, gw in [
        ("App-Client-eCapture", "10.182.10.10", "10.182.10.1"),
        ("Trusted-TLS-API", "10.182.20.10", "10.182.20.1"),
        ("Rogue-TLS-C2", "10.182.30.10", "10.182.30.1"),
    ]:
        dexec(nodes[name], f"ip addr replace {ip}/24 dev eth0 && ip link set eth0 up && ip route replace default via {gw}")

    # 2. Deploy Authenticated Firewall Policy API (:9000)
    dcp_text(FIREWALL_API_PY, nodes["Edge-Firewall-FRR"], "/usr/local/bin/fw_api.py")
    dexec(nodes["Edge-Firewall-FRR"], "killall -9 python3 2>/dev/null || true", check=False)
    dexec(nodes["Edge-Firewall-FRR"], f"ECAPTURE_LAB_API_KEY={API_KEY} nohup python3 /usr/local/bin/fw_api.py >/var/log/fw-api.log 2>&1 &")
    wait_port(nodes["Edge-Firewall-FRR"], "127.0.0.1", 9000)

    # 3. Generate self-signed TLS certs locally and deploy HTTPS (:443) servers on Trusted-TLS-API & Rogue-TLS-C2
    with tempfile.TemporaryDirectory() as td:
        tdp = pathlib.Path(td)
        for name, role, cn in [
            ("Trusted-TLS-API", "trusted-internal-api", "api.corp.internal"),
            ("Rogue-TLS-C2", "rogue-external-c2", "drop.evil-exfil.test"),
        ]:
            cid = nodes[name]
            key_p, crt_p = tdp / f"{name}.key", tdp / f"{name}.crt"
            subprocess.run(
                ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                 "-keyout", str(key_p), "-out", str(crt_p), "-days", "7", "-subj", f"/CN={cn}"],
                check=True, capture_output=True,
            )
            dexec(cid, "mkdir -p /etc/tls-lab")
            subprocess.run(["docker", "cp", str(key_p), f"{cid}:/etc/tls-lab/server.key"], check=True)
            subprocess.run(["docker", "cp", str(crt_p), f"{cid}:/etc/tls-lab/server.crt"], check=True)
            dcp_text(TLS_SERVER_PY, cid, "/usr/local/bin/tls_srv.py")
            dexec(cid, "killall -9 python3 2>/dev/null || true", check=False)
            dexec(cid, f"TLS_ROLE={role} nohup python3 /usr/local/bin/tls_srv.py >/var/log/tls-srv.log 2>&1 &")
            wait_port(cid, "127.0.0.1", 443)

    # 4. Deploy gojue/ecapture v2.12.2 onto App-Client-eCapture
    subprocess.run(["docker", "cp", str(ECAPTURE_BIN), f"{nodes['App-Client-eCapture']}:/usr/local/bin/ecapture"], check=True)
    dexec(nodes["App-Client-eCapture"], "chmod +x /usr/local/bin/ecapture && rm -f /var/log/ecapture-tls.log")
    print("1. Configured Edge-Firewall Policy API (:9000), TLS 1.3 HTTPS servers (:443), and gojue/ecapture v2.12.2.")


if __name__ == "__main__":
    main()
