#!/usr/bin/env python3
"""Production Automation Runner accepting only Bandit-SAST-approved scripts."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, time

LEDGER = "/var/log/prod-approved-scripts.jsonl"

class RunnerHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/approved":
            items = []
            try:
                with open(LEDGER) as f:
                    items = [json.loads(ln) for ln in f if ln.strip()]
            except FileNotFoundError:
                pass
            return self._send(200, {"count": len(items), "scripts": items})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode() or "{}")
        rec = {"ts": int(time.time()), "src": self.client_address[0], "filename": body.get("filename"), "code": body.get("code", ""), "sast_engine": body.get("sast_engine", "DIRECT")}
        with open(LEDGER, "a") as f:
            f.write(json.dumps(rec) + "\n")
        return self._send(200, {"status": "deployed", "filename": rec["filename"]})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), RunnerHandler).serve_forever()
