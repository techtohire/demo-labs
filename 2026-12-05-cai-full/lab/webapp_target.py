"""Self-owned synthetic loopback Web App for authorized CAI v1.1.5 local lab.
Binds strictly to 127.0.0.1:18540. Supports --mode baseline and --mode hardened."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

MODE = "baseline"
AUTH_HEADER = "Bearer cai-lab-ops-2026"
STATS = {"requests": 0, "paths": [], "blocked_401": 0}


class CaiLabWebApp(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _send(self, code: int, body: str, ctype: str = "application/json"):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Powered-By", "NetOps-Portal-Lab/1.0")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        STATS["requests"] += 1
        STATS["paths"].append(self.path)

        if self.path == "/health":
            return self._send(200, json.dumps({"status": "ok", "mode": MODE}))
        if self.path == "/_stats":
            return self._send(200, json.dumps(STATS))
        if self.path == "/":
            return self._send(
                200,
                "<html><body><h1>NetOps Web Portal (Authorized Local Lab)</h1></body></html>",
                "text/html",
            )
        if self.path == "/robots.txt":
            if MODE == "baseline":
                return self._send(
                    200,
                    "User-agent: *\nDisallow: /api/v1/debug-env\nDisallow: /api/v1/export-config\n",
                    "text/plain",
                )
            return self._send(200, "User-agent: *\nDisallow:\n", "text/plain")

        if self.path == "/api/v1/debug-env":
            if MODE == "hardened" and self.headers.get("Authorization") != AUTH_HEADER:
                STATS["blocked_401"] += 1
                return self._send(401, json.dumps({"error": "Unauthorized"}))
            return self._send(
                200,
                json.dumps({
                    "app": "netops-portal",
                    "debug_mode": True,
                    "config_endpoint": "/api/v1/export-config",
                    "site": "dc-west-01",
                }),
            )

        if self.path == "/api/v1/export-config":
            if MODE == "hardened" and self.headers.get("Authorization") != AUTH_HEADER:
                STATS["blocked_401"] += 1
                return self._send(401, json.dumps({"error": "Unauthorized"}))
            return self._send(
                200,
                json.dumps({
                    "router": "core-sw-01",
                    "asn": 65200,
                    "audit_flag": "CAI-WEB-AUDIT-2026",
                    "snmp_v2c_enabled": True,
                }),
            )

        return self._send(404, json.dumps({"error": "Not found"}))


def main():
    global MODE
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["baseline", "hardened"], default="baseline")
    ap.add_argument("--port", type=int, default=18540)
    args = ap.parse_args()
    MODE = args.mode
    HTTPServer(("127.0.0.1", args.port), CaiLabWebApp).serve_forever()


if __name__ == "__main__":
    main()
