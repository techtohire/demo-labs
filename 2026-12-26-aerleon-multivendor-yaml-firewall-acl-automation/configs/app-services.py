#!/usr/bin/env python3
import socket
import threading


def serve(port, banner):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", port))
    s.listen(32)
    while True:
        try:
            conn, _ = s.accept()
            conn.settimeout(1.0)
            try:
                conn.sendall(banner.encode())
            except Exception:
                pass
            conn.close()
        except Exception:
            pass


if __name__ == "__main__":
    threads = []
    for port, label in [(8080, "APP-API-8080"), (8443, "APP-HTTPS-8443"), (22, "APP-ADMIN-SSH-22")]:
        t = threading.Thread(target=serve, args=(port, f"OK {label}\n"), daemon=True)
        t.start()
        threads.append(t)
    for t in threads:
        t.join()
