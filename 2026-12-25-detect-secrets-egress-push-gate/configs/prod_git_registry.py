#!/usr/bin/env python3
"""Simulated production Git/config registry storing only secret-free approved pushes."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, time

LEDGER = "/var/log/prod-git-commits.jsonl"

class GitHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/commits":
            items = []
            try:
                with open(LEDGER) as f:
                    items = [json.loads(ln) for ln in f if ln.strip()]
            except FileNotFoundError:
                pass
            return self._send(200, {"count": len(items), "commits": items})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode() or "{}")
        rec = {"ts": int(time.time()), "src": self.client_address[0], "filename": body.get("filename"), "content": body.get("content", ""), "scanned_by": body.get("scanned_by", "DIRECT")}
        with open(LEDGER, "a") as f:
            f.write(json.dumps(rec) + "\n")
        return self._send(200, {"status": "stored", "filename": rec["filename"]})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), GitHandler).serve_forever()
