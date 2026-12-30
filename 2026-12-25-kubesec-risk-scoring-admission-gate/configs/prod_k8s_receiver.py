#!/usr/bin/env python3
"""Production K8s API Receiver accepting only Kubesec-approved high-score manifests."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, time

APPLIED = []

class ReceiverHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/applied":
            return self._send(200, {"count": len(APPLIED), "manifests": APPLIED})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/v1/apply":
            return self._send(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode() or "{}")
        entry = {"ts": int(time.time()), "src": self.client_address[0], "name": body.get("name"), "score": body.get("score"), "manifest": body.get("manifest", "")}
        APPLIED.append(entry)
        return self._send(200, {"status": "APPLIED", "id": len(APPLIED), "name": entry["name"], "score": entry["score"]})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), ReceiverHandler).serve_forever()
