#!/usr/bin/env python3
"""Backend HTTP/1.1 app node identifying itself as App-Blue or App-Green."""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NODE_NAME = sys.argv[1] if len(sys.argv) > 1 else "App-Node"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        payload = {
            "backend": NODE_NAME,
            "path": self.path,
            "status": "healthy" if self.path == "/health" else "served_ok",
            "xff": self.headers.get("X-Forwarded-For", self.client_address[0]),
        }
        body = (json.dumps(payload) + "\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
