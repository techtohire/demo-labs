#!/usr/bin/env python3
"""configs/compliance_hub.py — Centralized SOC Compliance Ingestion API on SOC-Compliance-Hub (:8080)."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REPORTS: list[dict] = []


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path == "/reset":
            REPORTS.clear()
            resp = b'{"reset": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)
            return
        if self.path != "/ingest":
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        body["src_ip"] = self.client_address[0]
        REPORTS.append(body)
        resp = json.dumps({"stored": True, "count": len(REPORTS), "phase": body.get("phase")}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def do_GET(self):
        if self.path == "/reports":
            resp = json.dumps({"count": len(REPORTS), "reports": REPORTS}, indent=2).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, *args):
        pass


class ReuseHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    ReuseHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
