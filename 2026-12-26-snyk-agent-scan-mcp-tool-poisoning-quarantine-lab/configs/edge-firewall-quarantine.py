#!/usr/bin/env python3
"""Authenticated Edge-Firewall MCP Quarantine API (:9000) using iptables-nft."""
import http.server
import json
import os
import subprocess

API_KEY = os.environ.get("FW_API_KEY", "mcp-quarantine-2026")
PORT = int(os.environ.get("FW_API_PORT", "9000"))
QUARANTINED = set()


def ipt(args):
    subprocess.run(["iptables-nft"] + args, check=False)


def reset_fw():
    ipt(["-F", "FORWARD"])
    ipt(["-P", "FORWARD", "ACCEPT"])
    QUARANTINED.clear()


def quarantine_ip(ip_addr: str):
    if ip_addr not in QUARANTINED:
        ipt(["-I", "FORWARD", "1", "-d", ip_addr, "-j", "DROP"])
        ipt(["-I", "FORWARD", "2", "-s", ip_addr, "-j", "DROP"])
        QUARANTINED.add(ip_addr)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth_ok(self) -> bool:
        return self.headers.get("X-API-Key") == API_KEY

    def do_GET(self):
        if self.path == "/quarantine":
            if not self._auth_ok():
                self._send(401, {"error": "unauthorized"})
                return
            self._send(200, {"quarantined_ips": sorted(QUARANTINED)})
        else:
            self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/quarantine":
            self._send(404, {"error": "not_found"})
            return
        if not self._auth_ok():
            self._send(401, {"error": "unauthorized"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads((self.rfile.read(length) or b"{}").decode())
        action = body.get("action")
        if action == "reset":
            reset_fw()
            self._send(200, {"status": "reset", "quarantined_ips": []})
        elif action == "block" and body.get("ip"):
            quarantine_ip(body["ip"])
            self._send(200, {"status": "quarantined", "quarantined_ips": sorted(QUARANTINED)})
        else:
            self._send(400, {"error": "invalid_request"})


if __name__ == "__main__":
    reset_fw()
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    srv.serve_forever()
