#!/usr/bin/env python3
"""Minimal SOC Webhook Alert Receiver for WatchYourLAN Shoutrrr notifications (port 9900)."""
import http.server
import json
import pathlib
import socketserver
import time

LOG_PATH = pathlib.Path("/var/log/soc-webhook-alerts.jsonl")


class WebhookHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="replace")
        event = {
            "received_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "path": self.path,
            "payload": body,
        }
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event) + "\n")
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok\n")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("0.0.0.0", 9900), WebhookHandler) as httpd:
        httpd.serve_forever()
