#!/usr/bin/env python3
"""Authenticated SOC/NOC Webhook Alert Receiver (10.158.30.10:9090) for Owloops/updo v0.6.3."""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("WEBHOOK_PORT", "9090"))
SECRET = os.environ.get("WEBHOOK_SECRET", "lab-updo-alert-2026")
LOCK = threading.Lock()
ALERTS = []


class SinkHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, obj):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/alerts":
            with LOCK:
                self._send(200, {"count": len(ALERTS), "alerts": list(ALERTS)})
        else:
            self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path == "/reset":
            with LOCK:
                ALERTS.clear()
            self._send(200, {"status": "cleared"})
            return
        if self.path != "/webhook":
            self._send(404, {"error": "not_found"})
            return
        if self.headers.get("X-Webhook-Secret") != SECRET:
            self._send(401, {"error": "unauthorized_webhook"})
            return
        n = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(n).decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"raw": raw}
        with LOCK:
            ALERTS.append({"received_at": round(time.time(), 3), "payload": payload})
        self._send(200, {"status": "accepted", "total": len(ALERTS)})

    def log_message(self, fmt, *args):
        pass


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ReusableHTTPServer(("0.0.0.0", PORT), SinkHandler)
    print(f"Webhook-Alert-Sink listening on 0.0.0.0:{PORT}", flush=True)
    srv.serve_forever()
