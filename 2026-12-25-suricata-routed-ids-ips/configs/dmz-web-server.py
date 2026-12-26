#!/usr/bin/env python3
"""Minimal DMZ Web/API server for Suricata GNS3 Lab (172.16.10.10:8080)."""
import http.server
import json
import socketserver


class DMZHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({
            "service": "dmz-portal-api",
            "host": "172.16.10.10",
            "path": self.path,
            "status": "ok",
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
    with socketserver.TCPServer(("0.0.0.0", 8080), DMZHandler) as httpd:
        httpd.serve_forever()
