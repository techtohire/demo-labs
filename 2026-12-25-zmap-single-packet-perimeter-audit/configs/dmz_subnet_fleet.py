#!/usr/bin/env python3
"""configs/dmz_subnet_fleet.py — Multi-IP DMZ Fleet Listener (.10, .11, .12) on Public :8080 & Shadow Redis :6379."""
import socket
import threading

RESPONSES = {
    8080: b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 18\r\n\r\nDMZ Public Web OK\n",
    6379: b"-ERR Shadow Redis Exposed\r\n",
}


def serve(port: int, payload: bytes):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", port))
    s.listen(64)
    while True:
        try:
            conn, _ = s.accept()
            conn.settimeout(1.0)
            try:
                conn.recv(512)
            except Exception:
                pass
            conn.sendall(payload)
            conn.close()
        except Exception:
            pass


def main():
    for port, payload in RESPONSES.items():
        threading.Thread(target=serve, args=(port, payload), daemon=True).start()
    threading.Event().wait()


if __name__ == "__main__":
    main()
