#!/usr/bin/env python3
"""configs/dmz_services.py — Multi-port DMZ services on 172.16.47.10 for Nmap -sS -sV -sC perimeter audit.

Exposes 4 services in Phase 1 so Nmap catches over-exposed management/DB ports, then proves Phase 2
Edge-FRR-FW hardening restricts external exposure strictly to public HTTP :8080!
"""
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class PublicWebHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "CorpEdgeHTTP/2.4"

    def do_GET(self):
        body = b"<!DOCTYPE html><html><head><title>Corp Public Portal</title></head><body><h1>Public DMZ Portal</h1></body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return


def banner_server(port: int, banner: bytes):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(32)
    while True:
        conn, _ = srv.accept()
        try:
            conn.settimeout(1.5)
            conn.sendall(banner)
            try:
                conn.recv(512)
            except Exception:
                pass
        finally:
            conn.close()


if __name__ == "__main__":
    threading.Thread(target=banner_server, args=(2222, b"SSH-2.0-OpenSSH_8.9p1 CorpAdmin\r\n"), daemon=True).start()
    threading.Thread(target=banner_server, args=(6379, b"-ERR NOAUTH Authentication required.\r\n"), daemon=True).start()
    threading.Thread(target=banner_server, args=(9000, b"HTTP/1.1 200 OK\r\nServer: InternalAdminAPI/1.0\r\nContent-Length: 18\r\n\r\n{\"admin\":\"secret\"}"), daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8080), PublicWebHandler).serve_forever()
