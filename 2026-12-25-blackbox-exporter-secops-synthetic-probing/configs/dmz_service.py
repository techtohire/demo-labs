#!/usr/bin/env python3
"""configs/dmz_service.py — Dual-protocol DMZ target (HTTP :8080/health + TCP banner :8443).

Supports dynamic SecOps incident injection via /tmp/dmz_mode:
  - healthy (default): HTTP 200 with verified JSON body
  - degraded:          HTTP 503 outage
  - defaced:           HTTP 200 with tampered body (caught by Blackbox fail_if_body_not_matches_regexp!)
"""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

MODE_FILE = Path("/tmp/dmz_mode")


def get_mode() -> str:
    try:
        return MODE_FILE.read_text().strip() or "healthy"
    except Exception:
        return "healthy"


class HealthHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        mode = get_mode()
        if mode == "degraded":
            raw = json.dumps({"service": "payment-api", "status": "unavailable"}).encode()
            self.send_response(503)
        elif mode == "defaced":
            raw = b"<html><body>UNAUTHORIZED CONTENT TAMPER DETECTED</body></html>"
            self.send_response(200)
        else:
            raw = json.dumps({"service": "payment-api", "integrity": "verified", "status": "ok"}).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        return


def tcp_banner_server():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", 8443))
    srv.listen(32)
    while True:
        conn, _ = srv.accept()
        try:
            conn.sendall(b"PAYMENT-GW-READY-v2\n")
        except Exception:
            pass
        finally:
            conn.close()


if __name__ == "__main__":
    t = threading.Thread(target=tcp_banner_server, daemon=True)
    t.start()
    HTTPServer(("0.0.0.0", 8080), HealthHandler).serve_forever()
