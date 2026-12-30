#!/usr/bin/env python3
"""Lightweight RFC 1035 (UDP/53 + TCP/53) & RFC 8484 DoH (HTTPS/8443) authoritative lab DNS server."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import base64, json, os, socket, ssl, struct, threading

RECORDS_FILE = "/etc/dns-records.json"
DEFAULT_RECORDS = {
    "app.corp.lab": {"A": "172.16.97.50"},
    "bgp.core.lab": {"A": "10.255.97.1"},
    "_dmarc.corp.lab": {"TXT": "v=DMARC1; p=reject; rua=mailto:secops@corp.lab"},
}

def load_records() -> dict:
    if os.path.exists(RECORDS_FILE):
        with open(RECORDS_FILE) as f:
            return json.load(f)
    return DEFAULT_RECORDS

def parse_qname(pkt: bytes, offset: int = 12):
    labels = []
    while offset < len(pkt):
        ln = pkt[offset]
        offset += 1
        if ln == 0:
            break
        labels.append(pkt[offset:offset + ln].decode("ascii", errors="ignore"))
        offset += ln
    qtype, qclass = struct.unpack("!HH", pkt[offset:offset + 4])
    return ".".join(labels).lower(), qtype, qclass, offset + 4

def build_dns_response(req: bytes) -> bytes:
    txid = req[:2]
    rd = req[2] & 0x01
    qname, qtype, qclass, qend = parse_qname(req, 12)
    question = req[12:qend]
    recs = load_records()
    entry = recs.get(qname)

    answers = b""
    ancount = 0
    rcode = 0
    if entry is None:
        rcode = 3  # NXDOMAIN
    elif qtype == 1 and "A" in entry:
        rdata = socket.inet_aton(entry["A"])
        answers = struct.pack("!HHHLH", 0xC00C, 1, 1, 60, len(rdata)) + rdata
        ancount = 1
    elif qtype == 16 and "TXT" in entry:
        txt = entry["TXT"].encode()
        rdata = bytes([len(txt)]) + txt
        answers = struct.pack("!HHHLH", 0xC00C, 16, 1, 60, len(rdata)) + rdata
        ancount = 1

    flags = (0x8400 | (0x0100 if rd else 0) | rcode)
    header = txid + struct.pack("!HHHHH", flags, 1, ancount, 0, 0)
    return header + question + answers

def serve_udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", 53))
    while True:
        data, addr = s.recvfrom(4096)
        if len(data) >= 12:
            s.sendto(build_dns_response(data), addr)

def serve_tcp():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", 53))
    s.listen(32)
    while True:
        conn, _ = s.accept()
        try:
            hdr = conn.recv(2)
            if len(hdr) == 2:
                ln = struct.unpack("!H", hdr)[0]
                req = conn.recv(ln)
                resp = build_dns_response(req)
                conn.sendall(struct.pack("!H", len(resp)) + resp)
        finally:
            conn.close()

class DoHHandler(BaseHTTPRequestHandler):
    def _reply(self, req_wire: bytes):
        resp = build_dns_response(req_wire)
        self.send_response(200)
        self.send_header("Content-Type", "application/dns-message")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)

    def do_POST(self):
        ln = int(self.headers.get("Content-Length", "0"))
        self._reply(self.rfile.read(ln))

    def do_GET(self):
        if "dns=" in self.path:
            b64 = self.path.split("dns=", 1)[1].split("&", 1)[0]
            b64 += "=" * (-len(b64) % 4)
            self._reply(base64.urlsafe_b64decode(b64))
        else:
            self.send_response(400)
            self.end_headers()

    def log_message(self, *args):
        pass

def serve_doh():
    srv = HTTPServer(("0.0.0.0", 8443), DoHHandler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain("/etc/doh-cert.pem", "/etc/doh-key.pem")
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    srv.serve_forever()

if __name__ == "__main__":
    if not os.path.exists(RECORDS_FILE):
        with open(RECORDS_FILE, "w") as f:
            json.dump(DEFAULT_RECORDS, f, indent=2)
    threading.Thread(target=serve_udp, daemon=True).start()
    threading.Thread(target=serve_tcp, daemon=True).start()
    serve_doh()
