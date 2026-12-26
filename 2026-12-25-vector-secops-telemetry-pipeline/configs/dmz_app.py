#!/usr/bin/env python3
"""DMZ HTTP application that serves endpoints and streams JSON telemetry over TCP/5514 to SOC-Vector."""
import json
import os
import socket
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

VECTOR_HOST = os.environ.get("VECTOR_HOST", "10.120.30.10")
VECTOR_PORT = int(os.environ.get("VECTOR_PORT", "5514"))
LISTEN_PORT = int(os.environ.get("DMZ_PORT", "8080"))


def ship_log(record: dict):
    line = (json.dumps(record) + "\n").encode("utf-8")
    try:
        with socket.create_connection((VECTOR_HOST, VECTOR_PORT), timeout=2.0) as sock:
            sock.sendall(line)
    except Exception:
        pass
    try:
        with open("/var/log/dmz-app.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
    except Exception:
        pass


class DMZHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _handle(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        query = parsed.query
        auth = self.headers.get("Authorization", "")
        src_ip = self.client_address[0]

        if path == "/healthz":
            status, body = 200, {"status": "ok", "service": "dmz-app"}
        elif path == "/api/orders":
            status, body = 200, {"orders": [{"id": "ORD-1042", "total": 149.50}]}
        elif path == "/admin/login":
            status, body = 401, {"error": "invalid_credentials"}
        elif path == "/api/v1/export":
            status, body = 403, {"error": "forbidden_admin_export"}
        else:
            status, body = 404, {"error": "not_found"}

        event = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "src_ip": src_ip,
            "method": self.command,
            "path": path,
            "query": query,
            "auth_header": auth,
            "status": status,
            "user_agent": self.headers.get("User-Agent", ""),
            "body_preview": f"req={path}?{query}",
        }
        ship_log(event)

        payload = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        self._handle()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length > 0:
            self.rfile.read(length)
        self._handle()


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", LISTEN_PORT), DMZHandler).serve_forever()
