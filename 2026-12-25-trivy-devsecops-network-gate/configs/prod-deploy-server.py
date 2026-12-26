#!/usr/bin/env python3
"""Protected Production Deployment Receiver for Trivy DevSecOps GNS3 Lab (10.70.30.10:9000)."""
import http.server
import json
import pathlib
import socketserver

STATE = pathlib.Path("/var/lib/prod-release.json")


class ProdHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        STATE.write_text(json.dumps(payload, indent=2))
        body = json.dumps({"status": "deployed", "release": payload.get("release")}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        body = STATE.read_bytes() if STATE.exists() else json.dumps({"release": "none"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    socketserver.TCPServer(("0.0.0.0", 9000), ProdHandler).serve_forever()
