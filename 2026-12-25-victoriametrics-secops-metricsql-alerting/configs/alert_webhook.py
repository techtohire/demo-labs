#!/usr/bin/env python3
"""Alertmanager-compatible webhook receiver capturing vmalert-prod JSON alerts on :9093."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time

LOCK = threading.Lock()
CAPTURED = []


class WebhookHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        if self.path == "/captured":
            with LOCK:
                body = json.dumps({"count": len(CAPTURED), "alerts": CAPTURED}, indent=2).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok\n")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"[]"
        try:
            items = json.loads(raw.decode("utf-8"))
        except Exception:
            items = []
        if isinstance(items, dict):
            items = [items]
        with LOCK:
            for item in items:
                item["_received_ts"] = round(time.time(), 2)
                CAPTURED.append(item)
            with open("/tmp/vmalert-webhook-alerts.json", "w", encoding="utf-8") as fh:
                json.dump(CAPTURED, fh, indent=2)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status":"accepted"}\n')


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9093), WebhookHandler).serve_forever()
