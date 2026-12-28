#!/usr/bin/env python3
"""configs/router_config_agent.py — Authenticated Router Telemetry & Remediation API (:8080)."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

API_TOKEN = os.environ.get("CONFIG_API_TOKEN", "conftest-lab-token-81")
STATE_FILE = Path("/var/lib/router-agent/running-config.json")


class AgentHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, payload: dict):
        body = json.dumps(payload, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth(self) -> bool:
        return self.headers.get("Authorization", "") == f"Bearer {API_TOKEN}"

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "service": "router-config-agent"})
            return
        if not self._auth():
            self._send(401, {"error": "unauthorized"})
            return
        if self.path == "/api/v1/config":
            self._send(200, json.loads(STATE_FILE.read_text()))
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if not self._auth():
            self._send(401, {"error": "unauthorized"})
            return
        if self.path != "/api/v1/config":
            self._send(404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        data = json.loads(self.rfile.read(length).decode())
        STATE_FILE.write_text(json.dumps(data, indent=2) + "\n")
        self._send(200, {"status": "updated", "hostname": data.get("hostname")})


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), AgentHandler).serve_forever()
