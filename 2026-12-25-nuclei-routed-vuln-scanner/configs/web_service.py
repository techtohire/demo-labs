#!/usr/bin/env python3
"""
Configurable demo web server supporting BOTH 'vulnerable' and 'hardened' modes
for ProjectDiscovery Nuclei YAML scanning & patch verification in GNS3.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

BIND_IP = sys.argv[1]
MODE = sys.argv[2]  # "vulnerable" or "hardened"


class DemoWebHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: str, ctype: str = "text/plain"):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if MODE == "hardened":
            self.send_header("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
            self.send_header("Content-Security-Policy", "default-src 'self'")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self._send(200, json.dumps({"host": BIND_IP, "mode": MODE, "status": "ok"}), "application/json")
        elif MODE == "vulnerable" and self.path == "/.env":
            self._send(200, "APP_ENV=lab\nDB_PASSWORD=LabDemoOnlyNotReal123\nAPI_SECRET_KEY=demo-key-0000\n")
        elif MODE == "vulnerable" and self.path == "/.git/config":
            self._send(200, "[core]\n\trepositoryformatversion = 0\n\tfilemode = true\n[remote \"origin\"]\n\turl = https://git.example.invalid/app.git\n")
        elif MODE == "vulnerable" and self.path == "/actuator/env":
            self._send(200, json.dumps({"activeProfiles": ["lab"], "propertySources": [{"name": "systemEnvironment"}]}), "application/json")
        else:
            self._send(404, "Not Found\n")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    HTTPServer((BIND_IP, 8080), DemoWebHandler).serve_forever()
