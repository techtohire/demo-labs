#!/usr/bin/env python3
"""
DMZ Web Application for ffuf v2.3.0 Fuzzing & Blue-Team Remediation Lab.
Mode 'vulnerable': exposes hidden /admin, /backup.sql, /.env, /api/v1/debug (weak X-API-Key).
Mode 'hardened': removes all sensitive endpoints and keeps only /health & / public.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODE = os.environ.get("APP_MODE", "vulnerable")

SENSITIVE_PATHS = {
    "/admin": (200, {"panel": "legacy-admin", "warning": "exposed_without_auth"}),
    "/backup.sql": (200, {"dump": "CREATE TABLE users (id INT, hash TEXT);", "rows": 1420}),
    "/.env": (200, {"DB_HOST": "172.16.190.50", "APP_ENV": "staging-leak-example"}),
    "/metrics": (200, {"http_requests_total": 9821, "uptime_sec": 44120}),
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, payload: dict):
        body = (json.dumps(payload) + "\n").encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-App-Posture", MODE)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/health"):
            return self._send(200, {"status": "ok", "service": "dmz-portal", "mode": MODE})
        if MODE == "vulnerable":
            if self.path in SENSITIVE_PATHS:
                code, data = SENSITIVE_PATHS[self.path]
                return self._send(code, data)
            if self.path == "/api/v1/debug":
                key = self.headers.get("X-API-Key", "")
                if key == "dev-debug-token-2026":
                    return self._send(200, {"debug": "enabled", "auth_bypass": "weak_static_key"})
                return self._send(401, {"error": "invalid_api_key"})
        return self._send(404, {"error": "not_found"})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    if len(sys.argv) > 1:
        MODE = sys.argv[1]
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
