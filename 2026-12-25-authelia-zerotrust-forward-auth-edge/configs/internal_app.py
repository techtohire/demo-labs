#!/usr/bin/env python3
"""configs/internal_app.py — Protected Internal Application (:8080) Behind Authelia Forward-Auth Gateway."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class AppHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        payload = {
            "service": "internal-protected-app",
            "host_header": self.headers.get("Host", ""),
            "path": self.path,
            "remote_user": self.headers.get("Remote-User", ""),
            "remote_groups": self.headers.get("Remote-Groups", ""),
            "remote_name": self.headers.get("Remote-Name", ""),
            "edge_gateway": self.headers.get("X-Edge-Gateway", ""),
        }
        body = json.dumps(payload, indent=2).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), AppHandler).serve_forever()
