#!/usr/bin/env python3
"""DMZ Application & Sysmon-for-Linux JSONL Telemetry Sensor (10.152.20.10:8080).
Records process/command telemetry for requests and ships structured JSONL events to Zircolite-SOC-Collector (:9100/ingest).
"""
import json
import os
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("APP_PORT", "8080"))
SOC_INGEST = os.environ.get("SOC_INGEST_URL", "http://10.152.30.10:9100/ingest")


def ship_event(ev: dict):
    req = urllib.request.Request(
        SOC_INGEST,
        data=json.dumps(ev).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status


class SensorHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, obj: dict):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "sensor": "dmz-app-01", "soc_ingest": SOC_INGEST})
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/exec-audit":
            self._send(404, {"error": "not_found"})
            return
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        ev = {
            "UtcTime": time.strftime("%Y-%m-%d %H:%M:%S.000", time.gmtime()),
            "EventID": 1,
            "Hostname": "dmz-app-01",
            "SourceIp": self.client_address[0],
            "User": body.get("user", "www-data"),
            "Image": body.get("image", "/bin/bash"),
            "ParentImage": body.get("parent", "/usr/sbin/sshd"),
            "CommandLine": body.get("cmdline", "ls -la"),
            "DestinationIp": body.get("dst_ip", ""),
        }
        soc_status = ship_event(ev)
        self._send(200, {"status": "logged", "soc_status": soc_status, "event": ev})

    def log_message(self, fmt, *args):
        pass


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ReusableHTTPServer(("0.0.0.0", PORT), SensorHandler)
    print(f"DMZ-App-Sensor listening on 0.0.0.0:{PORT} -> shipping to {SOC_INGEST}", flush=True)
    srv.serve_forever()
