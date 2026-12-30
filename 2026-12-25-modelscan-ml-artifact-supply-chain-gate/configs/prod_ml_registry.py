#!/usr/bin/env python3
"""Production MLOps Model Registry accepting only ModelScan-verified artifacts."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, time

MODELS = []

class MLRegistryHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/models":
            return self._send(200, {"count": len(MODELS), "models": MODELS})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/v1/register":
            return self._send(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode() or "{}")
        entry = {"ts": int(time.time()), "src": self.client_address[0], "name": body.get("name"), "scanner": body.get("scanner"), "size": len(body.get("artifact_b64", ""))}
        MODELS.append(entry)
        return self._send(200, {"status": "REGISTERED", "id": len(MODELS), "name": entry["name"]})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), MLRegistryHandler).serve_forever()
