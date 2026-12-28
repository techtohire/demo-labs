#!/usr/bin/env python3
"""configs/doh_upstream.py — Minimal RFC 8484 DNS-over-HTTPS (GET + POST) TLS server on Upstream-DoH-DNS (:443)."""
import base64
import socket
import ssl
import struct
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RECORDS = {
    "app.partner.lab": "10.66.30.50",
    "api.partner.lab": "10.66.30.51",
    "c2.evil.lab": "198.51.100.66",
}


def build_dns_response(req: bytes) -> bytes:
    if len(req) < 12:
        return b""
    tid = req[:2]
    idx = 12
    labels = []
    while idx < len(req) and req[idx] != 0:
        ln = req[idx]
        labels.append(req[idx + 1 : idx + 1 + ln].decode("ascii", errors="ignore"))
        idx += 1 + ln
    qname = ".".join(labels).lower()
    qend = idx + 5
    question = req[12:qend]
    qtype = struct.unpack("!H", req[idx + 1 : idx + 3])[0] if idx + 3 <= len(req) else 1

    # Reply cleanly to dnscrypt-proxy connectivity probes (TXT / A) and lab A queries
    ip = RECORDS.get(qname)
    if ip and qtype in (1, 255):
        hdr = tid + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0)
        ans = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + socket.inet_aton(ip)
        return hdr + question + ans
    if qtype == 16:  # TXT probe
        txt = b"doh-lab-ok"
        rdata = bytes([len(txt)]) + txt
        hdr = tid + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0)
        ans = b"\xc0\x0c" + struct.pack("!HHIH", 16, 1, 60, len(rdata)) + rdata
        return hdr + question + ans
    return tid + struct.pack("!HHHHH", 0x8183, 1, 0, 0, 0) + question


class DoHHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _reply_dns(self, query_wire: bytes):
        resp = build_dns_response(query_wire)
        self.send_response(200)
        self.send_header("Content-Type", "application/dns-message")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def do_POST(self):
        ln = int(self.headers.get("Content-Length", "0"))
        self._reply_dns(self.rfile.read(ln))

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        b64 = qs.get("dns", [""])[0]
        pad = "=" * ((4 - len(b64) % 4) % 4)
        self._reply_dns(base64.urlsafe_b64decode(b64 + pad))

    def log_message(self, *args):
        pass


class ReuseHTTPS(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ReuseHTTPS(("10.66.30.10", 443), DoHHandler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain("/etc/doh/doh.crt", "/etc/doh/doh.key")
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.serve_forever()
