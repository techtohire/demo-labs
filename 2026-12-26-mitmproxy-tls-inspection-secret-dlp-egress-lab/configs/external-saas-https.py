#!/usr/bin/env python3
"""External SaaS HTTPS Server (TLS 1.3 on :443) recording received payloads for zero-leakage verification."""
import http.server
import json
import os
import pathlib
import ssl
import time

CERT_FILE = os.environ.get("SAAS_CERT", "/etc/saas/saas-server.pem")
KEY_FILE = os.environ.get("SAAS_KEY", "/etc/saas/saas-server.key")
LOG_FILE = pathlib.Path(os.environ.get("SAAS_LOG", "/var/log/saas-received.jsonl"))
PORT = int(os.environ.get("SAAS_PORT", "443"))


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "healthy", "service": "external-saas-api"})
        else:
            self._send(404, {"error": "not_found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode(errors="ignore") if length > 0 else ""
        rec = {
            "ts": round(time.time(), 3),
            "path": self.path,
            "client_ip": self.client_address[0],
            "dlp_header": self.headers.get("X-DLP-Inspected"),
            "auth_header": self.headers.get("Authorization"),
            "body": raw,
        }
        with LOG_FILE.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        self._send(
            200,
            {
                "received": True,
                "dlp_header": rec["dlp_header"],
                "peer_ip": rec["client_ip"],
            },
        )


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=CERT_FILE, keyfile=KEY_FILE)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.serve_forever()
