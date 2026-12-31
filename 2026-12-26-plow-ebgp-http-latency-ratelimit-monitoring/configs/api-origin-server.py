#!/usr/bin/env python3
"""Rate-limited HTTP API Origin (10.142.20.10:8080) behind Core-FRR-AS65422.
- /api/v1/health: always 200 OK (for eBGP baseline & netem latency SLO probes)
- /api/v1/orders: token-bucket rate-limited (20 req/sec, burst 10 -> HTTP 429)
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = os.environ.get("API_HOST", "0.0.0.0")
PORT = int(os.environ.get("API_PORT", "8080"))
RATE_RPS = float(os.environ.get("API_RATE_RPS", "20.0"))
BURST = float(os.environ.get("API_BURST", "10.0"))

_LOCK = threading.Lock()
_TOKENS = BURST
_LAST = time.monotonic()
_COUNTS = {"health_200": 0, "orders_200": 0, "orders_429": 0}


def take_token() -> bool:
    global _TOKENS, _LAST
    with _LOCK:
        now = time.monotonic()
        _TOKENS = min(BURST, _TOKENS + (now - _LAST) * RATE_RPS)
        _LAST = now
        if _TOKENS >= 1.0:
            _TOKENS -= 1.0
            return True
        return False


class APIHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: dict):
        raw = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/api/v1/health":
            with _LOCK:
                _COUNTS["health_200"] += 1
            self._send(200, {"status": "ok", "asn": 65422, "zone": "api-origin"})
            return
        if self.path == "/api/v1/orders":
            if take_token():
                with _LOCK:
                    _COUNTS["orders_200"] += 1
                self._send(200, {"status": "accepted", "rate_limit_rps": RATE_RPS})
            else:
                with _LOCK:
                    _COUNTS["orders_429"] += 1
                self._send(429, {"error": "rate_limit_exceeded", "limit_rps": RATE_RPS})
            return
        if self.path == "/stats":
            with _LOCK:
                self._send(200, dict(_COUNTS))
            return
        self._send(404, {"error": "not_found"})

    def log_message(self, fmt, *args):
        pass


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ReusableThreadingHTTPServer((HOST, PORT), APIHandler)
    print(f"API-Origin listening on {HOST}:{PORT} (orders limit={RATE_RPS} rps)", flush=True)
    srv.serve_forever()
