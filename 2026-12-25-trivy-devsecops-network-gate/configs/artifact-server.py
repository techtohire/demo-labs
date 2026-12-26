#!/usr/bin/env python3
"""Minimal Artifact Repository HTTP Server for Trivy DevSecOps GNS3 Lab (10.70.20.10:8080)."""
import http.server
import pathlib
import socketserver

STORAGE = pathlib.Path("/var/lib/artifacts")
STORAGE.mkdir(parents=True, exist_ok=True)


class ArtifactHandler(http.server.BaseHTTPRequestHandler):
    def do_PUT(self):
        name = pathlib.Path(self.path.lstrip("/")).name
        length = int(self.headers.get("Content-Length", "0"))
        data = self.rfile.read(length)
        (STORAGE / name).write_bytes(data)
        self.send_response(201)
        self.end_headers()
        self.wfile.write(f"stored {name} ({len(data)} bytes)\n".encode())

    def do_GET(self):
        name = pathlib.Path(self.path.lstrip("/")).name
        fp = STORAGE / name
        if not fp.is_file():
            self.send_response(404)
            self.end_headers()
            return
        data = fp.read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    socketserver.TCPServer(("0.0.0.0", 8080), ArtifactHandler).serve_forever()
