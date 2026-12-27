#!/usr/bin/env python3
"""Protected Core-Router-API (:8000) recording all executed commands to prove zero unauthorized hits."""
import http.server
import json

EXECUTED: list[dict] = []


class CoreHandler(http.server.BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/log":
            return self._send(200, {"executed_count": len(EXECUTED), "executed": EXECUTED})
        return self._send(200, {"status": "core-router-ok"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode() or "{}")
        entry = {
            "source_ip": self.client_address[0],
            "verified_did": self.headers.get("X-AGT-Verified-DID", ""),
            "action": body.get("action", ""),
            "prompt": body.get("prompt", ""),
        }
        EXECUTED.append(entry)
        return self._send(200, {"core_router": "AS65800-Core-1", "executed": entry["action"], "bgp_neighbors_up": 4})

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    http.server.HTTPServer(("0.0.0.0", 8000), CoreHandler).serve_forever()
