#!/usr/bin/env python3
"""Minimal local lab DNS (UDP/53) and HTTP (TCP/80) server for the Wireshark GUI demo.
Runs inside an isolated Linux network namespace on RFC 5737 address 198.51.100.10.
Uses Python standard library only.
"""
import http.server
import json
import socket
import struct
import threading

BIND_IP = "198.51.100.10"

DNS_RECORDS = {
    "portal.lab.internal": "198.51.100.10",
    "api.lab.internal": "198.51.100.10",
    "switch01.lab.internal": "198.51.100.11",
}


def parse_qname(data: bytes, offset: int):
    labels = []
    while offset < len(data):
        length = data[offset]
        offset += 1
        if length == 0:
            break
        labels.append(data[offset : offset + length].decode("ascii", errors="ignore"))
        offset += length
    return ".".join(labels).lower(), offset


def build_dns_response(query: bytes) -> bytes:
    if len(query) < 12:
        return b""
    txid, flags, qdcount, _, _, _ = struct.unpack("!HHHHHH", query[:12])
    qname, qend = parse_qname(query, 12)
    question = query[12 : qend + 4]
    ip = DNS_RECORDS.get(qname)
    rd = flags & 0x0100
    if ip:
        resp_flags = 0x8180 | rd  # Standard response, no error
        header = struct.pack("!HHHHHH", txid, resp_flags, qdcount, 1, 0, 0)
        answer = (
            b"\xc0\x0c"
            + struct.pack("!HHIH", 1, 1, 300, 4)
            + socket.inet_aton(ip)
        )
        return header + question + answer
    else:
        resp_flags = 0x8183 | rd  # NXDOMAIN
        header = struct.pack("!HHHHHH", txid, resp_flags, qdcount, 0, 0, 0)
        return header + question


def run_dns():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((BIND_IP, 53))
    while True:
        data, addr = sock.recvfrom(512)
        resp = build_dns_response(data)
        if resp:
            sock.sendto(resp, addr)


class LabHTTPHandler(http.server.BaseHTTPRequestHandler):
    server_version = "LabPortal/1.0"
    sys_version = ""

    def do_GET(self):
        if self.path == "/status":
            body = json.dumps(
                {
                    "service": "lab-portal",
                    "node": "portal.lab.internal",
                    "address": BIND_IP,
                    "status": "healthy",
                    "uptime_hours": 48,
                },
                indent=2,
            ).encode("utf-8") + b"\n"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/health":
            body = b"OK - portal.lab.internal healthy on 198.51.100.10\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        else:
            body = b"404 Not Found - requested lab path does not exist\n"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


def main():
    t = threading.Thread(target=run_dns, daemon=True)
    t.start()
    httpd = http.server.ThreadingHTTPServer((BIND_IP, 80), LabHTTPHandler)
    print(f"Lab DNS (UDP/53) and HTTP (TCP/80) listening on {BIND_IP}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
