#!/usr/bin/env python3
"""configs/app_health_server.py — Lightweight HTTP Health Service (:8080/health) for Synthetic Probing."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

SVC_NAME = os.environ.get("SVC_NAME", "app-service")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({"service": SVC_NAME, "status": "healthy"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
