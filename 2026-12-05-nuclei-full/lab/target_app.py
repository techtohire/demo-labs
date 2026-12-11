"""Isolated loopback synthetic NetOps portal for authorized local Nuclei scanning ONLY (127.0.0.1:18190).

Uses Python stdlib http.server so it runs cleanly on Windows or WSL with zero external dependencies.
NEVER bind outside 127.0.0.1.
"""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


def make_handler(hardened: bool) -> type[BaseHTTPRequestHandler]:
    class LabHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _send(self, code: int, body: bytes, ctype: str = "text/plain") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            if hardened:
                self.send_header("Server", "webserver")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Security-Policy", "default-src 'self'")
                self.send_header("X-Content-Type-Options", "nosniff")
            else:
                self.send_header("Server", "NetOps-Portal/2.4.1-beta")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = self.path.split("?")[0]
            if path == "/":
                self._send(200, b"NetOps Lab Portal - Isolated 127.0.0.1 Target\n")
            elif path == "/.env":
                if hardened:
                    self._send(404, b"Not Found\n")
                else:
                    self._send(
                        200,
                        (
                            "APP_NAME=netops-portal-lab\n"
                            "APP_ENV=staging\n"
                            "DB_HOST=192.0.2.50\n"
                            "LAB_PLACEHOLDER_KEY=placeholder_synthetic_value_only\n"
                        ).encode(),
                    )
            elif path == "/.git/HEAD":
                if hardened:
                    self._send(404, b"Not Found\n")
                else:
                    self._send(200, b"ref: refs/heads/main\n")
            elif path == "/api/v1/debug/metrics":
                if hardened:
                    self._send(401, json.dumps({"error": "Authentication required"}).encode(), "application/json")
                else:
                    payload = {
                        "service": "netops-portal",
                        "debug_mode": True,
                        "managed_routers": [
                            "rtr-core-01.lab.internal (192.0.2.1)",
                            "rtr-edge-02.lab.internal (192.0.2.2)",
                        ],
                        "active_sessions": 4,
                    }
                    self._send(200, json.dumps(payload, separators=(",", ":")).encode(), "application/json")
            else:
                self._send(404, b"Not Found\n")

    return LabHandler


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 18190
    hardened = "--hardened" in sys.argv
    srv = HTTPServer(("127.0.0.1", port), make_handler(hardened))
    mode = "HARDENED" if hardened else "VULNERABLE"
    print(f"[TARGET] Synthetic NetOps Portal ({mode}) listening on http://127.0.0.1:{port}", flush=True)
    srv.serve_forever()
