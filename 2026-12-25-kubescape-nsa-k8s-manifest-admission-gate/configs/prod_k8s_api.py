#!/usr/bin/env python3
"""Simulated Production Kubernetes Apply API accepting only Kubescape-NSA-compliant manifests."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, time

LEDGER = "/var/log/prod-k8s-applied.jsonl"

class K8sHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/applied":
            items = []
            try:
                with open(LEDGER) as f:
                    items = [json.loads(ln) for ln in f if ln.strip()]
            except FileNotFoundError:
                pass
            return self._send(200, {"count": len(items), "manifests": items})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode() or "{}")
        rec = {"ts": int(time.time()), "src": self.client_address[0], "name": body.get("name"), "manifest": body.get("manifest", ""), "scanner": body.get("scanner", "DIRECT")}
        with open(LEDGER, "a") as f:
            f.write(json.dumps(rec) + "\n")
        return self._send(200, {"status": "applied", "name": rec["name"]})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), K8sHandler).serve_forever()
