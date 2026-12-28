#!/usr/bin/env python3
"""configs/private_app.py — Private LAN Internal Web App bound strictly to 127.0.0.1:8080 (Exposed ONLY via FRP TLS Tunnel)."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        body = json.dumps({
            "app": "private-lan-app",
            "path": self.path,
            "marker": "FRP_TUNNELED_INTERNAL_APP_57",
            "inbound_fw_ports_required": 0,
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8080), Handler).serve_forever()
