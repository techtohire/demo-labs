#!/usr/bin/env python3
"""Lightweight backend HTTP app (:8080) returning server identity and /health for HAProxy active checks."""
import http.server
import json
import sys

NAME = sys.argv[1] if len(sys.argv) > 1 else "backend-a"


class AppHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        body = json.dumps({"status": "ok", "backend": NAME, "path": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("0.0.0.0", 8080), AppHandler).serve_forever()
