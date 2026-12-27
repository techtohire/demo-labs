#!/usr/bin/env python3
"""
DMZ Web API that inspects incoming requests and ships structured JSON security telemetry
in real time to Grafana Loki (/loki/api/v1/push) across Core-FRR.
"""
import json
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOKI_PUSH_URL = "http://10.200.10.10:3100/loki/api/v1/push"


def push_to_loki(record: dict):
    ts_ns = str(time.time_ns())
    payload = {
        "streams": [
            {
                "stream": {
                    "job": "dmz-api",
                    "env": "prod",
                    "host": "dmz-app",
                },
                "values": [[ts_ns, json.dumps(record)]],
            }
        ]
    }
    req = urllib.request.Request(
        LOKI_PUSH_URL,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3):
            pass
    except Exception:
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _reply(self, code: int, body_obj: dict, event: str):
        src_ip = self.client_address[0]
        push_to_loki({
            "src_ip": src_ip,
            "method": self.command,
            "path": self.path,
            "status": code,
            "event": event,
        })
        raw = (json.dumps(body_obj) + "\n").encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        p_low = self.path.lower()
        if "union" in p_low or "or+1=1" in p_low or "select" in p_low or "'--" in p_low:
            return self._reply(403, {"error": "sqli_blocked"}, "sqli_blocked")
        if self.path.startswith("/login"):
            if self.headers.get("X-Auth") == "valid-session":
                return self._reply(200, {"status": "login_ok"}, "auth_success")
            return self._reply(401, {"error": "invalid_credentials"}, "auth_failed")
        return self._reply(200, {"status": "ok", "service": "dmz-api"}, "http_ok")

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
