#!/usr/bin/env python3
import http.server, json, socketserver, threading, time

LOCK = threading.Lock()
TOKENS = 35.0
MAX_TOKENS = 35.0
REFILL_RATE = 35.0
LAST = time.monotonic()

def take_token():
    global TOKENS, LAST
    with LOCK:
        now = time.monotonic()
        TOKENS = min(MAX_TOKENS, TOKENS + (now - LAST) * REFILL_RATE)
        LAST = now
        if TOKENS >= 1.0:
            TOKENS -= 1.0
            return True
        return False

class APIHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if take_token():
            body = json.dumps({"status": "ok", "service": "prod-api-as65342"}).encode()
            self.send_response(200)
        else:
            body = json.dumps({"error": "rate_limit_exceeded"}).encode()
            self.send_response(429)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == "__main__":
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("172.16.121.20", 8080), APIHandler) as httpd:
        httpd.serve_forever()
