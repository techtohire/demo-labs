#!/usr/bin/env python3
"""Lightweight multi-port TCP byte sink for deterministic lab flow generation."""

import signal
import socketserver
import sys
import threading


class ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class DrainHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        total = 0
        while True:
            chunk = self.request.recv(65536)
            if not chunk:
                break
            total += len(chunk)
        peer_ip, peer_port = self.client_address
        local_port = self.server.server_address[1]
        print(
            f"tcp-sink port={local_port} peer={peer_ip}:{peer_port} received_bytes={total}",
            flush=True,
        )


def main() -> None:
    if len(sys.argv) < 2 or not sys.argv[1].strip():
        print("Usage: tcp_sink.py <port1,port2,...>", file=sys.stderr)
        sys.exit(2)

    ports = [int(p.strip()) for p in sys.argv[1].split(",") if p.strip()]
    servers = []
    threads = []
    stop_event = threading.Event()

    def _shutdown(signum, _frame):
        print(f"tcp-sink received signal {signum}, shutting down", flush=True)
        stop_event.set()

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    for port in ports:
        srv = ReusableThreadingTCPServer(("0.0.0.0", port), DrainHandler)
        t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True)
        t.start()
        servers.append(srv)
        threads.append(t)
        print(f"tcp-sink listening on 0.0.0.0:{port}", flush=True)

    stop_event.wait()
    for srv in servers:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    main()
