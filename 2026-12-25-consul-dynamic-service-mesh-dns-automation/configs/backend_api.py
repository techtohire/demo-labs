#!/usr/bin/env python3
"""Health-checked backend Corp API node (runs on App-Node-A .11 & App-Node-B .12)."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os

NODE_ID = os.environ.get("NODE_ID", "app-node")
NODE_IP = os.environ.get("NODE_IP", "172.16.26.11")


class BackendHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        payload = {"status": "ok", "node": NODE_ID, "ip": NODE_IP, "path": self.path}
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), BackendHandler).serve_forever()
