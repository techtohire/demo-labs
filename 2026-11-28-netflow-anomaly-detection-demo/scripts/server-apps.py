#!/usr/bin/env python3
"""Lightweight lab HTTP + upload sink server for NetFlow/IPFIX anomaly testing."""
import http.server
import socketserver
import threading
import sys

class LabHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"OK lab-server response\n" * 40
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        remaining = length
        while remaining > 0:
            chunk = self.rfile.read(min(65536, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
        resp = f"Received {length} bytes\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def log_message(self, fmt, *args):
        pass

class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

def serve(port):
    srv = ThreadedHTTPServer(("0.0.0.0", port), LabHandler)
    srv.serve_forever()

if __name__ == "__main__":
    ports = [int(p) for p in sys.argv[1:]] or [80]
    for p in ports[1:]:
        threading.Thread(target=serve, args=(p,), daemon=True).start()
    print(f"[server-apps] Listening on TCP ports {ports}", flush=True)
    serve(ports[0])
