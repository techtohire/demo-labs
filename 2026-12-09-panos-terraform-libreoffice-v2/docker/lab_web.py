#!/usr/bin/env python3
"""Tiny HTTP + HTTPS + admin-port lab web server for dmz-web-01 and ext-client-01."""
import http.server
import os
import socketserver
import ssl
import subprocess
import sys
import threading

ROLE = sys.argv[1] if len(sys.argv) > 1 else "dmz-web-01"
IP_LABEL = sys.argv[2] if len(sys.argv) > 2 else "198.51.100.20"


class LabHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        proto = "HTTPS" if isinstance(self.connection, ssl.SSLSocket) else "HTTP"
        port = self.server.server_address[1]
        body = (
            f"<!doctype html><html><head><title>{ROLE} Lab Portal</title></head>"
            f"<body style='font-family:sans-serif;background:#fff;color:#111;padding:24px'>"
            f"<h1>{ROLE} ({IP_LABEL})</h1>"
            f"<p>Protocol: {proto} on port {port} | Path: {self.path}</p>"
            f"<p>Status: OK (RFC 5737 Lab-Only Target)</p>"
            f"</body></html>\n"
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ReuseTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


def ensure_cert(cert_path: str, key_path: str) -> None:
    if os.path.exists(cert_path) and os.path.exists(key_path):
        return
    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048",
            "-keyout", key_path, "-out", cert_path,
            "-days", "365", "-nodes",
            "-subj", f"/CN={ROLE}.lab.internal",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def serve_port(port: int, use_tls: bool = False) -> None:
    srv = ReuseTCPServer(("0.0.0.0", port), LabHandler)
    if use_tls:
        ensure_cert("/tmp/lab.crt", "/tmp/lab.key")
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain("/tmp/lab.crt", "/tmp/lab.key")
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.serve_forever()


if __name__ == "__main__":
    threads = [
        threading.Thread(target=serve_port, args=(80, False), daemon=True),
        threading.Thread(target=serve_port, args=(443, True), daemon=True),
        threading.Thread(target=serve_port, args=(8080, False), daemon=True),
    ]
    for t in threads:
        t.start()
    print(f"Serving {ROLE} ({IP_LABEL}) on HTTP:80, HTTPS:443, Admin:8080", flush=True)
    for t in threads:
        t.join()
