#!/usr/bin/env python3
"""configs/private_app.py — Isolated Private-App (:8080) verifying NGINX mTLS identity headers."""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

HIT_COUNT = 0


class PrivateAppHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        global HIT_COUNT
        HIT_COUNT += 1
        body = {
            "status": "ok",
            "service": "private-vault-api",
            "path": self.path,
            "client_dn": self.headers.get("X-Client-DN", "NONE"),
            "client_verify": self.headers.get("X-Client-Verify", "NONE"),
            "real_ip": self.headers.get("X-Real-IP", self.client_address[0]),
            "hit": HIT_COUNT,
        }
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        return


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), PrivateAppHandler).serve_forever()
