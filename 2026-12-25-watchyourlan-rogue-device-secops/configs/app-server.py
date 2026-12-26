#!/usr/bin/env python3
"""Protected Internal Application Server for WatchYourLAN SecOps Lab (10.40.20.11:8000)."""
import http.server
import json
import socketserver


class AppHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({
            "service": "internal-erp-app",
            "host": "10.40.20.11",
            "client_ip": self.client_address[0],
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
    with socketserver.TCPServer(("0.0.0.0", 8000), AppHandler) as httpd:
        httpd.serve_forever()
