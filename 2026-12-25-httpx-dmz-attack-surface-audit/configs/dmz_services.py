#!/usr/bin/env python3
"""
Multi-service DMZ host (172.16.150.10) simulating 4 distinct HTTP/HTTPS attack-surface endpoints:
  - :80   Legacy unencrypted Admin Portal (Server: Apache/2.4.49)
  - :8080 Internal Swagger/API Gateway (X-Powered-By: Express)
  - :8443 Hardened Enterprise HTTPS Portal (TLS cert CN=dmz-portal.corp.example)
  - :9090 Exposed Prometheus/Debug Metrics Endpoint
"""
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

CERT_FILE = "/etc/dmz-tls/portal.crt"
KEY_FILE = "/etc/dmz-tls/portal.key"

SERVICES = {
    80: {
        "server": "Apache/2.4.49 (Unix)",
        "powered": "PHP/7.4.33",
        "title": "Legacy Intranet Admin Login",
        "body": "<html><head><title>Legacy Intranet Admin Login</title></head><body><h1>Legacy Admin Portal (HTTP)</h1></body></html>",
    },
    8080: {
        "server": "uvicorn",
        "powered": "Express",
        "title": "Internal Orders Swagger API v2",
        "body": "<html><head><title>Internal Orders Swagger API v2</title></head><body><h1>Swagger UI - Internal API</h1></body></html>",
    },
    8443: {
        "server": "Enterprise-Edge",
        "powered": "",
        "title": "Corp Customer Portal (Hardened HTTPS)",
        "body": "<html><head><title>Corp Customer Portal (Hardened HTTPS)</title></head><body><h1>Authorized TLS Portal</h1></body></html>",
    },
    9090: {
        "server": "Prometheus/2.54.0",
        "powered": "Go-pprof",
        "title": "Prometheus Debug Metrics & Pprof",
        "body": "<html><head><title>Prometheus Debug Metrics &amp; Pprof</title></head><body><pre>go_goroutines 42\nhttp_requests_total 1204</pre></body></html>",
    },
}


def make_handler(port: int):
    cfg = SERVICES[port]

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def version_string(self):
            return cfg["server"]

        def do_GET(self):
            payload = cfg["body"].encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            if cfg["powered"]:
                self.send_header("X-Powered-By", cfg["powered"])
            if port == 8443:
                self.send_header("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return Handler


def serve(port: int, use_tls: bool = False):
    srv = HTTPServer(("0.0.0.0", port), make_handler(port))
    if use_tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=CERT_FILE, keyfile=KEY_FILE)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.serve_forever()


if __name__ == "__main__":
    threads = []
    for port in (80, 8080, 8443, 9090):
        t = threading.Thread(target=serve, args=(port, port == 8443), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()
