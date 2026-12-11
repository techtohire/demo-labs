#!/usr/bin/env python3
"""Minimal loopback-only HTTP service used to demonstrate HashiCorp Nomad orchestration."""
import http.server
import json
import os
import socket

PORT = int(os.environ.get("NOMAD_PORT_http", "8080"))
VER = os.environ.get("APP_VERSION", "v1")
ALLOC = os.environ.get("NOMAD_SHORT_ALLOC_ID", "local")
HOST = socket.gethostname()


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        payload = {
            "service": "web-service",
            "version": VER,
            "alloc": ALLOC,
            "port": PORT,
            "host": HOST,
            "status": "ok",
        }
        body = (json.dumps(payload, indent=2) + "\n").encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        print(f"[web-service {VER}] alloc={ALLOC} handled GET {self.path} -> 200 OK", flush=True)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    print(f"[web-service {VER}] starting alloc={ALLOC} on 127.0.0.1:{PORT}", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
