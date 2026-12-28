#!/usr/bin/env python3
"""configs/anycast_app.py — Anycast HTTP service listening on 0.0.0.0:8080 (VIP 198.51.100.42).

Reads EDGE_NAME and EDGE_IP from environment variables; returns HTTP 503 on /health
when /tmp/edge_healthy is absent so ExaBGP's watchdog automatically withdraws the BGP route!
"""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

EDGE_NAME = os.environ.get("EDGE_NAME", "Anycast-Edge-A")
EDGE_IP = os.environ.get("EDGE_IP", "172.16.42.10")
HEALTH_FLAG = Path("/tmp/edge_healthy")
HITS = 0


class AnycastHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        global HITS
        if self.path == "/health":
            if HEALTH_FLAG.exists():
                raw = json.dumps({"status": "healthy", "edge": EDGE_NAME}).encode()
                self.send_response(200)
            else:
                raw = json.dumps({"status": "unhealthy", "edge": EDGE_NAME}).encode()
                self.send_response(503)
        else:
            HITS += 1
            raw = json.dumps({
                "status": "ok",
                "anycast_vip": "198.51.100.42",
                "served_by": EDGE_NAME,
                "edge_ip": EDGE_IP,
                "hit": HITS,
            }).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        return


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), AnycastHandler).serve_forever()
