#!/usr/bin/env python3
"""
Protected App-Backend API (172.16.90.10:8080) sitting behind Coraza WAF.
Tracks every request that reaches the backend so verify.py can prove ZERO OWASP attacks
ever bypassed Coraza WAF to hit application code!
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

STATS = {"total_hits": 0, "paths": []}


class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/stats":
            body = json.dumps(STATS).encode()
        else:
            STATS["total_hits"] += 1
            STATS["paths"].append(self.path)
            qs = parse_qs(parsed.query)
            body = json.dumps({
                "service": "App-Backend",
                "status": "ok",
                "path": parsed.path,
                "query": qs,
                "backend": "172.16.90.10:8080",
                "total_hits": STATS["total_hits"],
            }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("172.16.90.10", 8080), AppHandler).serve_forever()
