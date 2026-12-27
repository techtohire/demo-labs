#!/usr/bin/env python3
"""Legacy Plaintext Treasury API (10.153.20.10:8080) — Protected by Ghostunnel v1.12.0 mTLS Sidecar."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = os.environ.get("API_HOST", "0.0.0.0")
PORT = int(os.environ.get("API_PORT", "8080"))


class LegacyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        if self.path == "/ledger":
            payload = {
                "service": "legacy-treasury-api",
                "account": "CORP-TREASURY-991",
                "secret_token": "MTLS-PROTECTED-LEDGER-OK",
                "peer_proxy_ip": self.client_address[0],
            }
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)
            return
        raw = b'{"error":"not_found"}'
        self.send_response(404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        pass


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ReusableHTTPServer((HOST, PORT), LegacyHandler)
    print(f"Legacy-Plaintext-API listening on http://{HOST}:{PORT}", flush=True)
    srv.serve_forever()
