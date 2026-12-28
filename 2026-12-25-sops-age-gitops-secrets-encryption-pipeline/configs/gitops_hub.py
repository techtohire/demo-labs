#!/usr/bin/env python3
"""configs/gitops_hub.py — Lightweight GitOps encrypted YAML artifact repository (:8080) for Demo #71."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STORE = Path("/tmp/gitops-store")
STORE.mkdir(parents=True, exist_ok=True)


class HubHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        name = Path(self.path.strip("/")).name or "secrets.enc.yaml"
        length = int(self.headers.get("Content-Length", "0"))
        data = self.rfile.read(length)
        (STORE / name).write_bytes(data)
        body = f'{{"stored":"{name}","bytes":{len(data)}}}\n'.encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        name = Path(self.path.strip("/")).name or "secrets.enc.yaml"
        target = STORE / name
        if not target.exists():
            self.send_response(404)
            self.end_headers()
            return
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/x-yaml")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", 8080), HubHandler)
    srv.allow_reuse_address = True
    srv.serve_forever()
