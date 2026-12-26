#!/usr/bin/env python3
"""Minimal Internal Corp HR/Payroll API for Suricata GNS3 Lab (10.10.20.10:8000)."""
import http.server
import json
import socketserver


class CorpHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({
            "service": "corp-internal-hr",
            "host": "10.10.20.10",
            "path": self.path,
            "classification": "confidential",
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("0.0.0.0", 8000), CorpHandler) as httpd:
        httpd.serve_forever()
