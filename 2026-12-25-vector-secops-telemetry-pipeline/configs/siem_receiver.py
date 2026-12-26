#!/usr/bin/env python3
"""Lightweight SOC SIEM Webhook Collector on SOC-SIEM (10.120.40.10:8080)."""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

ALERT_LOG = os.environ.get("SIEM_ALERT_LOG", "/var/log/siem/received-alerts.jsonl")
LISTEN_PORT = int(os.environ.get("SIEM_PORT", "8080"))
LOCK = threading.Lock()
ALERTS = []


class SIEMHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_POST(self):
        if self.path != "/alerts":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8", errors="ignore")
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"raw": raw}
        items = payload if isinstance(payload, list) else [payload]
        os.makedirs(os.path.dirname(ALERT_LOG), exist_ok=True)
        with LOCK:
            with open(ALERT_LOG, "a", encoding="utf-8") as fh:
                for item in items:
                    item["_siem_received_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    ALERTS.append(item)
                    fh.write(json.dumps(item) + "\n")
        resp = json.dumps({"accepted": len(items), "total": len(ALERTS)}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def do_GET(self):
        if self.path == "/stats":
            with LOCK:
                by_source = {}
                by_action = {}
                for a in ALERTS:
                    s = a.get("event_source", "unknown")
                    act = a.get("action", "unknown")
                    by_source[s] = by_source.get(s, 0) + 1
                    by_action[act] = by_action.get(act, 0) + 1
                summary = {
                    "total_alerts": len(ALERTS),
                    "by_source": by_source,
                    "by_action": by_action,
                    "sample_alerts": ALERTS[:5],
                }
            resp = json.dumps(summary, indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"SOC-SIEM Collector Ready\n")


if __name__ == "__main__":
    os.makedirs(os.path.dirname(ALERT_LOG), exist_ok=True)
    HTTPServer(("0.0.0.0", LISTEN_PORT), SIEMHandler).serve_forever()
