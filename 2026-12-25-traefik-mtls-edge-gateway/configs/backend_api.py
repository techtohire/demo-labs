#!/usr/bin/env python3
"""Protected Backend API (172.16.170.10:8080) sitting strictly behind Traefik mTLS Edge Gateway."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        return

    def do_GET(self):
        if self.path.startswith("/admin"):
            body = {"zone": "internal-admin", "status": "admin_access_granted", "xff": self.headers.get("X-Forwarded-For", "")}
        else:
            body = {"zone": "protected-api", "status": "mtls_verified_ok", "path": self.path, "xff": self.headers.get("X-Forwarded-For", "")}
        raw = json.dumps(body).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
