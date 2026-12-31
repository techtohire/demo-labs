#!/usr/bin/env python3
"""Threaded HTTP API with token-bucket rate limiter (HTTP 429 on bursts) for Vegeta SLA benchmarking."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, threading, time

LOCK = threading.Lock()
TOKENS = 35.0
MAX_TOKENS = 35.0
REFILL_PER_SEC = 40.0
LAST = time.monotonic()
STATS = {"ok_200": 0, "limited_429": 0}

def allow_req():
    global TOKENS, LAST
    now = time.monotonic()
    with LOCK:
        TOKENS = min(MAX_TOKENS, TOKENS + (now - LAST) * REFILL_PER_SEC)
        LAST = now
        if TOKENS >= 1.0:
            TOKENS -= 1.0
            STATS["ok_200"] += 1
            return True
        STATS["limited_429"] += 1
        return False

class ApiHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/v1/stats":
            body = json.dumps(STATS).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if allow_req():
            body = b'{"status":"ok","service":"prod-bgp-api"}'
            self.send_response(200)
        else:
            body = b'{"status":"rate_limited","retry_after_ms":100}'
            self.send_response(429)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), ApiHandler).serve_forever()
