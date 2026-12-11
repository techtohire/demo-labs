#!/usr/bin/env python3
"""
Safe isolated RFC 5737 traffic generator for the ntopng Web GUI Hands-On Lab.
Generates HTTP, DNS, SSH-banner, and ICMP flows between 198.51.100.0/24 (local)
and 203.0.113.0/24 + 192.0.2.53 (remote in network namespace labns).
Run with:
  sudo ip netns exec labns python3 lab_traffic_gen.py --mode server &
  sudo python3 lab_traffic_gen.py --mode client &
"""
import argparse
import http.server
import socket
import socketserver
import struct
import subprocess
import threading
import time
import random


class PayloadHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        size = 4096 if "large" in self.path else 1024
        body = (b"ntopng-lab-payload-" * (size // 19 + 1))[:size]
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


class ThreadingHTTP(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def run_http_server(ip, port):
    srv = ThreadingHTTP((ip, port), PayloadHandler)
    srv.serve_forever()


def run_ssh_banner_server(ip, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((ip, port))
    s.listen(16)
    while True:
        try:
            conn, _ = s.accept()
            conn.settimeout(2.0)
            conn.sendall(b"SSH-2.0-OpenSSH_9.6p1 Ubuntu-lab\r\n")
            try:
                conn.recv(256)
            except Exception:
                pass
            conn.close()
        except Exception:
            pass


def run_dns_server(ip, port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((ip, port))
    while True:
        try:
            data, addr = s.recvfrom(512)
            if len(data) < 12:
                continue
            txid = data[:2]
            # Standard DNS response header (QR=1, AA=1, 1 question, 1 answer)
            resp = txid + b"\x85\x80\x00\x01\x00\x01\x00\x00\x00\x00" + data[12:]
            # Pointer to name at offset 12, Type A, Class IN, TTL 60, RDLEN 4, 203.0.113.10
            resp += b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04" + socket.inet_aton("203.0.113.10")
            s.sendto(resp, addr)
        except Exception:
            pass


def build_dns_query(name):
    txid = struct.pack("!H", random.randint(1, 65535))
    hdr = txid + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"
    q = b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00"
    return hdr + q + b"\x00\x01\x00\x01"


def http_client_burst(src_ip, dst_ip, dst_port, path):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(2.0)
        s.bind((src_ip, 0))
        s.connect((dst_ip, dst_port))
        req = f"GET {path} HTTP/1.1\r\nHost: app.lab.internal\r\nConnection: close\r\n\r\n".encode()
        s.sendall(req)
        while s.recv(4096):
            pass
        s.close()
    except Exception:
        pass


def ssh_client_burst(src_ip, dst_ip, dst_port):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(2.0)
        s.bind((src_ip, 0))
        s.connect((dst_ip, dst_port))
        s.recv(256)
        s.sendall(b"SSH-2.0-LabClient_1.0\r\n")
        time.sleep(0.05)
        s.close()
    except Exception:
        pass


def dns_client_burst(src_ip, dst_ip, name):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(1.5)
        s.bind((src_ip, 0))
        s.sendto(build_dns_query(name), (dst_ip, 53))
        s.recvfrom(512)
        s.close()
    except Exception:
        pass


def run_servers():
    threads = [
        threading.Thread(target=run_http_server, args=("203.0.113.10", 80), daemon=True),
        threading.Thread(target=run_http_server, args=("203.0.113.20", 8080), daemon=True),
        threading.Thread(target=run_ssh_banner_server, args=("203.0.113.20", 22), daemon=True),
        threading.Thread(target=run_dns_server, args=("192.0.2.53", 53), daemon=True),
    ]
    for t in threads:
        t.start()
    while True:
        time.sleep(60)


def run_clients():
    domains = ["web.lab.internal", "api.lab.internal", "metrics.lab.internal", "portal.lab.internal"]
    i = 0
    while True:
        http_client_burst("198.51.100.10", "203.0.113.10", 80, "/large" if i % 2 == 0 else "/index.html")
        http_client_burst("198.51.100.20", "203.0.113.20", 8080, "/api/v1/status")
        dns_client_burst("198.51.100.10", "192.0.2.53", domains[i % len(domains)])
        dns_client_burst("198.51.100.20", "192.0.2.53", domains[(i + 1) % len(domains)])
        if i % 3 == 0:
            ssh_client_burst("198.51.100.30", "203.0.113.20", 22)
        if i % 4 == 0:
            subprocess.run(
                ["ping", "-I", "198.51.100.30", "-c", "2", "-W", "1", "203.0.113.10"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        i += 1
        time.sleep(1.0)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["server", "client"], required=True)
    args = p.parse_args()
    if args.mode == "server":
        run_servers()
    else:
        run_clients()
