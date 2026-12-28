#!/usr/bin/env python3
"""configs/dmz_multiport.py — Multi-port DMZ target server on 172.16.52.10 for Masscan stateless SYN audit."""
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class PublicHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        body = b'{"status":"ok","service":"dmz-public-web"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return


def tcp_listener(port: int, banner: bytes):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(64)
    while True:
        conn, _ = srv.accept()
        try:
            conn.settimeout(1.0)
            conn.sendall(banner)
        except Exception:
            pass
        finally:
            conn.close()


if __name__ == "__main__":
    for p, b in (
        (443, b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nOK"),
        (2375, b"HTTP/1.1 200 OK\r\nServer: Docker-Exposed-API\r\nContent-Length: 2\r\n\r\n{}"),
        (8080, b"HTTP/1.1 200 OK\r\nServer: Internal-Admin\r\nContent-Length: 2\r\n\r\n{}"),
        (9200, b"HTTP/1.1 200 OK\r\nServer: Elastic-Unauth\r\nContent-Length: 2\r\n\r\n{}"),
    ):
        threading.Thread(target=tcp_listener, args=(p, b), daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 80), PublicHandler).serve_forever()
