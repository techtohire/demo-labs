#!/usr/bin/env python3
"""configs/dmz_services.py — Runs 3 segmented DMZ TCP endpoints (:443 HTTPS API, :8443 Telemetry, :5432 DB)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


def make_handler(name: str, port: int):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            body = json.dumps({"service": name, "port": port, "status": "ok"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main():
    services = [("https-api", 443), ("telemetry-api", 8443), ("postgres-db", 5432)]
    threads = []
    for name, port in services:
        srv = HTTPServer(("0.0.0.0", port), make_handler(name, port))
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
