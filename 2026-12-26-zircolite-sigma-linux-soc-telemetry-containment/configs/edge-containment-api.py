#!/usr/bin/env python3
"""Authenticated Containment API on Edge-FRR-FW (10.152.30.1:9000).
Dynamically blocks offending source IPs via iptables-nft when triggered by Zircolite Sigma detections.
"""
import ipaddress
import json
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("CONTAIN_PORT", "9000"))
TOKEN = os.environ.get("CONTAIN_TOKEN", "lab-zircolite-soc-2026")
BLOCKED_IPS = []


class ContainHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, obj: dict):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/blocked":
            self._send(200, {"blocked_ips": BLOCKED_IPS})
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/contain-ip":
            self._send(404, {"error": "not_found"})
            return
        if self.headers.get("X-Auth-Token") != TOKEN:
            self._send(401, {"error": "unauthorized"})
            return
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        ip = body.get("ip", "").strip()
        try:
            ipaddress.IPv4Address(ip)
        except Exception:
            self._send(400, {"error": "invalid_ipv4"})
            return
        if ip not in BLOCKED_IPS:
            subprocess.run(["iptables-nft", "-I", "FORWARD", "1", "-s", ip, "-j", "DROP"], check=True)
            BLOCKED_IPS.append(ip)
        self._send(200, {"status": "contained", "ip": ip, "rule": body.get("rule", "sigma_critical"), "blocked_ips": BLOCKED_IPS})

    def log_message(self, fmt, *args):
        pass


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ReusableHTTPServer(("0.0.0.0", PORT), ContainHandler)
    print(f"Edge-FRR-FW Containment API listening on 0.0.0.0:{PORT}", flush=True)
    srv.serve_forever()
