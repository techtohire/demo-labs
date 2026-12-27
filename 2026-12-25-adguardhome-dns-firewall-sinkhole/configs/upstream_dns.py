#!/usr/bin/env python3
"""Lightweight authoritative RFC 1035 UDP/53 DNS responder on Upstream-DNS (198.51.100.53)."""
import json
import socket
import struct
import time

RECORDS = {
    "safe.partner.example": "198.51.100.80",
    "docs.vendor.example": "198.51.100.81",
    "beacon.evil-c2.example": "198.51.100.66",
    "exfil.ransomware.example": "198.51.100.67",
    "pool.cryptominer.example": "198.51.100.68",
    "sso.phish-login.example": "198.51.100.69",
}
LOG_PATH = "/var/log/upstream-dns.jsonl"


def parse_qname(data: bytes, offset: int = 12):
    labels = []
    pos = offset
    while pos < len(data):
        ln = data[pos]
        if ln == 0:
            pos += 1
            break
        labels.append(data[pos + 1 : pos + 1 + ln].decode("ascii", errors="ignore"))
        pos += 1 + ln
    qtype, qclass = struct.unpack("!HH", data[pos : pos + 4])
    return ".".join(labels).lower(), qtype, qclass, pos + 4


def build_response(query: bytes, qname: str, qtype: int, qend: int):
    tid = query[:2]
    ip = RECORDS.get(qname)
    if ip and qtype == 1:
        flags = 0x8180  # Standard response, no error
        hdr = tid + struct.pack("!HHHHH", flags, 1, 1, 0, 0)
        question = query[12:qend]
        ans = struct.pack("!HHHLH", 0xC00C, 1, 1, 60, 4) + socket.inet_aton(ip)
        return hdr + question + ans, ip
    flags = 0x8183 if not ip else 0x8180  # NXDOMAIN or NOERROR empty
    hdr = tid + struct.pack("!HHHHH", flags, 1, 0, 0, 0)
    return hdr + query[12:qend], None


def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", 53))
    while True:
        data, addr = sock.recvfrom(1024)
        try:
            qname, qtype, _, qend = parse_qname(data)
            resp, ans_ip = build_response(data, qname, qtype, qend)
            sock.sendto(resp, addr)
            with open(LOG_PATH, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "client_ip": addr[0],
                    "qname": qname,
                    "qtype": qtype,
                    "answer": ans_ip,
                }) + "\n")
        except Exception:
            continue


if __name__ == "__main__":
    main()
