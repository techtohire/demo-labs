#!/usr/bin/env python3
"""Lightweight multi-port TCP service simulator for DMZ-Web-App & Internal-DB in GNS3."""
import socket
import sys
import threading

ROLE = sys.argv[1] if len(sys.argv) > 1 else "dmz"

SERVICES = {
    "dmz": {
        80: b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 26\r\n\r\nDMZ_PUBLIC_WEB_PORT_80_OK\n",
        443: b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 28\r\n\r\nDMZ_PUBLIC_HTTPS_PORT_443_OK\n",
        8080: b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 33\r\n\r\nSHADOW_DEBUG_ADMIN_CONSOLE_EXPOSED\n",
        6379: b"+PONG SHADOW_REDIS_UNAUTH_EXPOSED\r\n",
    },
    "db": {
        5432: b"INTERNAL_POSTGRES_5432_BANNER_EXPOSED\n",
        9200: b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 43\r\n\r\n{\"cluster\":\"internal-es\",\"exposed\":true}\n",
    },
}


def serve_port(port: int, payload: bytes):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(64)
    while True:
        try:
            conn, _ = srv.accept()
            conn.settimeout(0.4)
            try:
                conn.recv(512)
            except Exception:
                pass
            try:
                conn.sendall(payload)
            except Exception:
                pass
            conn.close()
        except Exception:
            pass


def main():
    ports = SERVICES.get(ROLE, SERVICES["dmz"])
    threads = []
    for port, payload in ports.items():
        t = threading.Thread(target=serve_port, args=(port, payload), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
