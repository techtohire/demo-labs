#!/usr/bin/env python3
"""
Protected backend DMZ web application (DMZ-WebApp: 172.16.80.10:8080).
Returns HTTP 200 OK for valid application endpoints and authentic HTTP 404 Not Found
for unknown/probed paths so CrowdSec's Nginx behavioral scenarios trigger naturally.
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

VALID_PATHS = {"/", "/health", "/api/status", "/api/products"}


class DMZHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split("?")[0]
        client_ip = self.headers.get("X-Real-IP", self.client_address[0])
        if path in VALID_PATHS:
            body = json.dumps({
                "service": "DMZ-WebApp",
                "status": "ok",
                "path": path,
                "client_ip": client_ip,
                "backend": "172.16.80.10:8080",
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            body = json.dumps({"error": "not_found", "path": path}).encode()
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("172.16.80.10", 8080), DMZHandler).serve_forever()
