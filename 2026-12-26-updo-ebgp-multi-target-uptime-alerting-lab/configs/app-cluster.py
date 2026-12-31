#!/usr/bin/env python3
"""Multi-endpoint DMZ Application Cluster (10.158.20.10:8080) with live fault injection."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("APP_PORT", "8080"))
STATE = {"checkout_mode": "ok"}  # ok | http503 | bad_body


class AppHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, body: bytes, ctype: str = "text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, b"STATUS:HEALTHY service=api-health\n")
        elif self.path == "/portal":
            self._send(200, b"PORTAL_ONLINE service=customer-portal\n")
        elif self.path == "/checkout":
            mode = STATE["checkout_mode"]
            if mode == "ok":
                self._send(200, b"CHECKOUT_READY service=payments-checkout\n")
            elif mode == "http503":
                self._send(503, b"SERVICE_UNAVAILABLE upstream_db=down\n")
            else:
                self._send(200, b"MAINTENANCE_BANNER_CORRUPTED\n")
        else:
            self._send(404, b"not found\n")

    def do_POST(self):
        if self.path != "/admin/fault":
            self._send(404, b'{"error":"not_found"}', "application/json")
            return
        n = int(self.headers.get("Content-Length", "0"))
        data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        mode = data.get("checkout_mode", "ok")
        if mode not in ("ok", "http503", "bad_body"):
            self._send(400, b'{"error":"invalid_mode"}', "application/json")
            return
        STATE["checkout_mode"] = mode
        self._send(200, json.dumps({"checkout_mode": mode}).encode("utf-8"), "application/json")

    def log_message(self, fmt, *args):
        pass


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ReusableHTTPServer(("0.0.0.0", PORT), AppHandler)
    print(f"App-Cluster-DMZ listening on 0.0.0.0:{PORT}", flush=True)
    srv.serve_forever()
